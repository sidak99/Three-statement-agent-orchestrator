"""Import a dated provider-neutral consensus CSV into the Stage 4 model inputs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import runpy
from datetime import date, datetime
from pathlib import Path
from pprint import pformat
from tempfile import TemporaryDirectory

from model_period_layout import canonical_period, consensus_period_columns, fiscal_period
from project_paths import models_dir
from stage4_va_post_process import STANDARD_METRICS
from ticker_config import ConsensusData


def snapshot_date(value: str) -> str:
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value or parsed > date.today():
        raise ValueError('Snapshot date must be YYYY-MM-DD and cannot be in the future')
    return value


def read_csv(path: Path, columns: dict[str, str]) -> tuple[dict, dict]:
    values = {}
    kpis = {}
    seen = set()
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rows = csv.DictReader(handle)
        if not {'metric', 'period', 'value'}.issubset(rows.fieldnames or []):
            raise ValueError('CSV requires metric,period,value headers')
        for row in rows:
            try:
                if None in row or any(row[field] is None for field in ('metric', 'period', 'value')):
                    raise ValueError('Malformed row')
                metric = row['metric'].strip().lower()
                is_kpi = metric.startswith('kpi:')
                if is_kpi:
                    metric = metric.removeprefix('kpi:')
                    if not re.fullmatch(r'[a-z][a-z0-9_]*', metric):
                        raise ValueError(f'Invalid KPI name {metric!r}')
                elif metric not in STANDARD_METRICS:
                    raise ValueError(f'Unknown standard metric {metric!r}. Prefix sector KPIs with kpi:')
                period = canonical_period(row['period'])
                if period not in columns:
                    raise ValueError(f'Period {period} is outside the configured model layout')
                value = float(row['value'].strip())
                if not math.isfinite(value):
                    raise ValueError('Estimate must be a finite number')
                key = (metric, columns[period])
                unique = (is_kpi, key)
                if unique in seen:
                    raise ValueError(f'Duplicate estimate for {metric} in {period}')
                seen.add(unique)
                (kpis if is_kpi else values)[key] = value
            except ValueError as exc:
                raise ValueError(f'{path.name} line {rows.line_num}: {exc}') from exc
    return values, kpis


def omitted_metrics(entries: list[str]) -> dict[str, str]:
    missing = {}
    for entry in entries:
        metric, _, reason = entry.partition('=')
        metric, reason = metric.strip().lower(), reason.strip()
        if metric not in STANDARD_METRICS - {'revenue'} or not reason or metric in missing:
            raise ValueError('--not-tracked requires a unique non-revenue standard metric and a source-specific reason')
        missing[metric] = reason
    return missing


def coverage_failures(consensus: ConsensusData, time_axis, spec: dict) -> list[str]:
    """Check provider coverage against the active workbook periods and declared limits."""
    fails = []
    coverage = consensus.period_columns
    slot, year = fiscal_period(time_axis.last_reported_period)
    periods_per_year = {'quarterly': 4, 'semi_annual': 2, 'annual': 1}[time_axis.reporting_frequency]
    final_slot = not slot or int(slot[1:]) == periods_per_year
    forecast_year = year + int(final_slot)
    periods_by_col = {col: period for period, col in coverage.items()}
    cells = consensus.values
    missing = consensus.metrics_not_tracked
    tracked = {metric for metric, _ in cells}

    if 'revenue' not in tracked:
        fails.append('Revenue consensus is required')
    if set(missing) & tracked:
        fails.append('Metrics declared not tracked also appear in the CSV')
    if consensus.quarterly_not_available and any(fiscal_period(periods_by_col[col])[0] for _, col in cells):
        fails.append('An annual-only reason conflicts with subannual estimates in the CSV')
    horizon = None
    if consensus.coverage_through:
        horizon_label = periods_by_col.get(consensus.coverage_through, '')
        if not horizon_label or fiscal_period(horizon_label)[0]:
            fails.append('Coverage horizon must identify an annual period in the workbook')
        else:
            _, horizon = fiscal_period(horizon_label)
            if horizon < forecast_year:
                fails.append('Consensus coverage ends before the first forecast fiscal year')
            if any(fiscal_period(periods_by_col[col])[1] > horizon
                   for values in (cells, consensus.kpi_values) for _, col in values):
                fails.append(f'CSV contains estimates after declared coverage through {horizon_label}')
    for metric, requirements in spec.items():
        if metric in missing:
            continue
        for offset in requirements['annual_fys']:
            target_year = forecast_year + offset
            if horizon is not None and target_year > horizon:
                continue
            fy = f'FY{target_year % 100:02d}'
            if fy in coverage and (metric, coverage[fy]) not in cells:
                fails.append(f'Missing {metric} consensus for {fy}')
        if not slot or not requirements['quarterly_current_fy'] or consensus.quarterly_not_available:
            continue
        if horizon is not None and forecast_year > horizon:
            continue
        first = 1 if final_slot else int(slot[1:]) + 1
        for position in range(first, periods_per_year + 1):
            label = f'{slot[0]}{position} FY{forecast_year % 100:02d}'
            if label in coverage and (metric, coverage[label]) not in cells:
                fails.append(f'Missing {metric} consensus for {label}')
    return fails


def consensus_fields(consensus: ConsensusData) -> dict:
    """Fields owned by the CSV import and carried into the reviewed config."""
    return {
        'values': consensus.values,
        'kpi_values': consensus.kpi_values,
        'snapshot_date': consensus.snapshot_date,
        'source': consensus.source,
        'input_format': consensus.input_format,
        'period_columns': consensus.period_columns,
        'metrics_not_tracked': consensus.metrics_not_tracked,
        'quarterly_not_available': consensus.quarterly_not_available,
        'coverage_through': consensus.coverage_through,
    }


def csv_artifact(consensus: ConsensusData, ticker: str) -> dict:
    record = consensus_fields(consensus)
    for field in ('values', 'kpi_values'):
        record[field] = [[metric, col, value] for (metric, col), value in sorted(record[field].items())]
    return {'ticker': ticker, **record}


def csv_fingerprint(consensus: ConsensusData, ticker: str) -> str:
    payload = json.dumps(csv_artifact(consensus, ticker), sort_keys=True, allow_nan=False)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def main() -> int:
    from audit_data_coverage import COVERAGE_SPEC

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ticker', type=str.upper)
    parser.add_argument('--csv', required=True, type=Path)
    parser.add_argument('--config', required=True, type=Path, help='Reviewed ticker draft with the model time axis')
    parser.add_argument('--source', required=True, help='Name of the estimates provider')
    parser.add_argument('--snapshot-date', required=True, help='Date of the source estimates in YYYY-MM-DD')
    parser.add_argument('--coverage-through', help='Last fiscal year covered, if the provider has a limited horizon')
    parser.add_argument('--annual-only-reason', default='', help='Why the provider publishes no subannual estimates')
    parser.add_argument('--not-tracked', action='append', default=[], metavar='METRIC=REASON')
    parser.add_argument('--out-dir', type=Path, help='Directory for Stage 4 artifacts (default is the model output directory)')
    args = parser.parse_args()

    try:
        config = runpy.run_path(str(args.config))['CONFIG']
        if config.identity.ticker.upper() != args.ticker:
            raise ValueError(f'Config ticker {config.identity.ticker!r} does not match {args.ticker!r}')
        if not args.source.strip():
            raise ValueError('Supply the estimates provider name')
        columns = consensus_period_columns(config)
        values, kpis = read_csv(args.csv, columns)
        horizon = canonical_period(args.coverage_through) if args.coverage_through else None
        if horizon and (not horizon.startswith('FY') or horizon not in columns):
            raise ValueError('--coverage-through must be an annual period in the workbook')
        consensus = ConsensusData(
            values=values, kpi_values=kpis, source=args.source.strip(), input_format='csv',
            snapshot_date=snapshot_date(args.snapshot_date), period_columns=columns,
            coverage_through=columns[horizon] if horizon else None,
            quarterly_not_available=args.annual_only_reason.strip(),
            metrics_not_tracked=omitted_metrics(args.not_tracked),
        )
        fails = coverage_failures(consensus, config.time_axis, COVERAGE_SPEC)
        output = args.out_dir or (
            Path(config.identity.output_path).parent if config.identity.output_path else models_dir(args.ticker)
        )
        output.mkdir(parents=True, exist_ok=True)
        stem = f'{args.ticker}_stage4'
        artifact = csv_artifact(consensus, args.ticker)
        fields = pformat(consensus_fields(consensus), width=100, sort_dicts=False)
        snippet = f'from ticker_config import ConsensusData\n\nCONSENSUS = ConsensusData(**{fields})\n'
        check = {
            'ticker': args.ticker, 'stage': '4', 'generated_at': datetime.now().isoformat(timespec='seconds'),
            'source': consensus.source, 'snapshot_date': consensus.snapshot_date,
            'consensus_fingerprint': csv_fingerprint(consensus, args.ticker),
            'pass_status': 'FAIL' if fails else 'PASS',
            'counts': {'fails': len(fails), 'warns': 0},
            'fails': [{'message': failure} for failure in fails],
        }
        files = {
            f'{stem}_consensus_input.json': json.dumps(artifact, indent=2, allow_nan=False) + '\n',
            f'{stem}_consensus_snippet.py': snippet,
            f'{stem}_check.json': json.dumps(check, indent=2) + '\n',
        }
        with TemporaryDirectory(dir=output) as pending:
            for name, body in files.items():
                (Path(pending) / name).write_text(body, encoding='utf-8')
            # The check is published last and identifies the exact snapshot it covers.
            for name in files:
                (Path(pending) / name).replace(output / name)
        print(f"Stage 4 {check['pass_status']} from {consensus.source}. Artifacts written to {output}")
        for failure in fails:
            print(f'  - {failure}')
        return int(bool(fails))
    except (OSError, ValueError, KeyError, csv.Error) as exc:
        parser.exit(1, f'Consensus import failed: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
