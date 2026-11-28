"""Compare an alternative-data signal with a model's fiscal-period baselines."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class Period:
    label: str
    start: date
    end: date
    minimum_observations: int
    prior_period: str | None
    reported_actual: float | None
    base_case: float | None


def nonempty_text(value, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be nonempty text')
    return value.strip()


def iso_date(value, field: str) -> date:
    value = nonempty_text(value, field)
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f'{field} must be a valid YYYY-MM-DD date') from exc
    if parsed.isoformat() != value:
        raise ValueError(f'{field} must use YYYY-MM-DD')
    return parsed


def number(value, field: str) -> float:
    try:
        if isinstance(value, bool):
            raise ValueError
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{field} must be a finite number') from exc
    if not math.isfinite(result):
        raise ValueError(f'{field} must be a finite number')
    return result


def load_config(path: Path) -> tuple[dict, list[Period]]:
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(config, dict):
        raise ValueError('The config must be a JSON object')
    for field in ('metric', 'signal', 'model_unit', 'signal_unit'):
        nonempty_text(config.get(field), field)
    raw_periods = config.get('periods')
    if not isinstance(raw_periods, list) or not raw_periods:
        raise ValueError('Supply at least one fiscal period under periods')

    periods = []
    for item in raw_periods:
        if not isinstance(item, dict):
            raise ValueError('Each fiscal period must be a JSON object')
        label = nonempty_text(item.get('label'), 'period label')
        start = iso_date(item.get('start'), f'{label} start')
        end = iso_date(item.get('end'), f'{label} end')
        minimum = item.get('minimum_observations')
        if start >= end:
            raise ValueError(f'{label} must end after its start')
        if type(minimum) is not int or not 1 <= minimum <= (end - start).days:
            raise ValueError(f'{label} minimum_observations must be between 1 and the number of days')
        prior = item.get('prior_period')
        actual = item.get('reported_actual')
        base = item.get('base_case')
        periods.append(Period(
            label, start, end, minimum,
            nonempty_text(prior, f'{label} prior_period') if prior is not None else None,
            number(actual, f'{label} reported_actual') if actual is not None else None,
            number(base, f'{label} base_case') if base is not None else None,
        ))

    periods.sort(key=lambda period: period.start)
    by_label = {period.label: period for period in periods}
    if len(by_label) != len(periods):
        raise ValueError('Fiscal period labels must be unique')
    for previous, current in zip(periods, periods[1:]):
        if previous.end > current.start:
            raise ValueError(f'Fiscal periods overlap: {previous.label}, {current.label}')
    for period in periods:
        if period.prior_period is not None:
            prior = by_label.get(period.prior_period)
            if prior is None or prior.end > period.start:
                raise ValueError(f'{period.label} prior_period must name an earlier configured period')
    return config, periods


def add_observation(observations: dict[date, float], day: date, value) -> None:
    if day in observations:
        raise ValueError(f'Duplicate observation for {day}. Aggregate observations by date first.')
    observations[day] = number(value, f'observation for {day}')


def read_csv(path: Path) -> dict[date, float]:
    observations = {}
    with path.open(encoding='utf-8-sig', newline='') as file:
        rows = csv.DictReader(file)
        if not {'date', 'value'}.issubset(rows.fieldnames or []):
            raise ValueError('CSV must have date and value columns')
        for row in rows:
            day = iso_date(row['date'], f'CSV line {rows.line_num} date')
            add_observation(observations, day, row['value'])
    return observations


def snowflake_query(config: dict, start: date, end: date) -> tuple[str, tuple[str, str, str]]:
    source = config.get('snowflake')
    if not isinstance(source, dict):
        raise ValueError('Supply the snowflake view, date_column and value_column in the config')
    identifier = r'[A-Za-z_][A-Za-z0-9_$]*'
    view = nonempty_text(source.get('view'), 'snowflake view')
    date_column = nonempty_text(source.get('date_column'), 'snowflake date_column')
    value_column = nonempty_text(source.get('value_column'), 'snowflake value_column')
    if not re.fullmatch(rf'{identifier}(?:\.{identifier}){{2}}', view):
        raise ValueError('snowflake view must use DATABASE.SCHEMA.VIEW with standard unquoted names')
    for column in (date_column, value_column):
        if not re.fullmatch(identifier, column):
            raise ValueError('Snowflake columns must use standard unquoted names')
    day = f'"{date_column.upper()}"'
    value = f'"{value_column.upper()}"'
    sql = (
        f'SELECT {day} AS OBSERVATION_DATE, SUM({value}) AS OBSERVATION_VALUE\n'
        'FROM IDENTIFIER(?)\n'
        f"WHERE {day} >= TO_DATE(?, 'YYYY-MM-DD') AND {day} < TO_DATE(?, 'YYYY-MM-DD')\n"
        f'  AND {value} IS NOT NULL\n'
        'GROUP BY 1 ORDER BY 1'
    )
    return sql, (view, start.isoformat(), end.isoformat())


def read_snowflake(
    connection_name: str, sql: str, params: tuple[str, str, str],
) -> tuple[dict[date, float], str | None]:
    try:
        import snowflake.connector
    except ModuleNotFoundError as exc:
        if exc.name not in {'snowflake', 'snowflake.connector'}:
            raise
        raise ValueError('Install the optional connector with pip install -r requirements-snowflake.txt') from exc

    observations = {}
    try:
        with snowflake.connector.connect(connection_name=connection_name, paramstyle='qmark') as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                for day, value in cursor:
                    if type(day) is not date:
                        raise ValueError('Snowflake date_column must be a DATE column. Cast it in the view.')
                    add_observation(observations, day, value)
                return observations, cursor.sfqid
    except snowflake.connector.Error as exc:
        raise ValueError(f'Snowflake could not read the configured view: {exc}') from exc


def growth(current: float | None, prior: float | None) -> float | None:
    if current is None or prior is None or prior <= 0:
        return None
    return round(number((current / prior - 1) * 100, 'computed growth'), 6)


def gap(signal: float | None, baseline: float | None) -> float | None:
    if signal is None or baseline is None:
        return None
    return round(number(signal - baseline, 'computed growth gap'), 6)


def compare(config: dict, periods: list[Period], observations: dict[date, float], as_of: date) -> dict:
    by_label = {period.label: period for period in periods}
    results = {}
    for period in periods:
        cutoff = min(period.end, as_of)
        values = [value for day, value in observations.items() if period.start <= day < cutoff]
        total = math.fsum(values) if values else None
        coverage = (
            'incomplete_period' if period.end > as_of else
            'insufficient_observations' if len(values) < period.minimum_observations else
            'comparable'
        )
        prior = by_label.get(period.prior_period)
        prior_result = results.get(period.prior_period)
        signal_growth = None
        if coverage == 'comparable' and prior_result is not None and prior_result['coverage'] == 'comparable':
            signal_growth = growth(total, prior_result['signal_total'])
        prior_actual = prior.reported_actual if prior else None
        actual_growth = growth(period.reported_actual, prior_actual)
        base_growth = growth(period.base_case, prior_actual)
        results[period.label] = {
            'label': period.label,
            'start': period.start.isoformat(),
            'end_exclusive': period.end.isoformat(),
            'prior_period': period.prior_period,
            'coverage': coverage,
            'observations': len(values),
            'minimum_observations': period.minimum_observations,
            'signal_total': total,
            'reported_actual': period.reported_actual,
            'base_case': period.base_case,
            'signal_growth_pct': signal_growth,
            'reported_growth_pct': actual_growth,
            'base_case_growth_pct': base_growth,
            'signal_vs_reported_pp': gap(signal_growth, actual_growth),
            'signal_vs_base_case_pp': gap(signal_growth, base_growth),
        }
    return {
        'schema_version': 1,
        'metric': config['metric'],
        'signal': config['signal'],
        'model_unit': config['model_unit'],
        'signal_unit': config['signal_unit'],
        'as_of_exclusive': as_of.isoformat(),
        'periods': list(results.values()),
    }


def write_json(document: dict, output: Path | None) -> None:
    body = json.dumps(document, indent=2, allow_nan=False) + '\n'
    if output is None:
        print(body, end='')
        return
    with NamedTemporaryFile(dir=output.parent, mode='w', encoding='utf-8', delete=False) as temporary:
        path = Path(temporary.name)
        try:
            temporary.write(body)
            temporary.close()
            os.replace(path, output)
        finally:
            temporary.close()
            path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True, help='Fiscal periods and comparison inputs')
    parser.add_argument('--as-of', required=True, help='First date excluded from panel observations (YYYY-MM-DD)')
    parser.add_argument('--output', type=Path, help='Write JSON to this file. Default is standard output.')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--csv', type=Path, help='Local CSV with one observation per date')
    source.add_argument('--snowflake-connection', help='Named Snowflake Python Connector profile')
    source.add_argument('--show-query', action='store_true', help='Print the SQL and date bounds without connecting')
    args = parser.parse_args()

    try:
        input_paths = {path.resolve() for path in (args.config, args.csv) if path is not None}
        if args.output is not None and args.output.resolve() in input_paths:
            raise ValueError('Choose an output path different from the config and CSV inputs')
        config, periods = load_config(args.config)
        as_of = iso_date(args.as_of, 'as-of')
        start, end = periods[0].start, min(periods[-1].end, as_of)
        if start >= end:
            raise ValueError('No configured observation dates precede as-of')
        if args.csv is not None:
            observations = read_csv(args.csv)
            provenance = {'kind': 'csv', 'file': args.csv.name}
        else:
            sql, params = snowflake_query(config, start, end)
            if args.show_query:
                write_json({'sql': sql, 'parameters': params}, args.output)
                return
            observations, query_id = read_snowflake(args.snowflake_connection, sql, params)
            provenance = {'kind': 'snowflake', 'view': params[0], 'query_id': query_id}

        report = compare(config, periods, observations, as_of)
        report['source'] = provenance
        write_json(report, args.output)
    except (OSError, ValueError, OverflowError, csv.Error) as exc:
        parser.exit(1, f'Alt-data cross-check failed: {exc}\n')


if __name__ == '__main__':
    main()
