"""C.5.3 M5 — build a ready-to-spawn staged-critique prompt for a ticker + stage.

Per ARCHITECTURE.md Principle 4 + ROADMAP C.5.3. Reads the stage check artifact +
related stage outputs, fills the template `templates/critique_stage<N>_prompt.md`
with ticker-specific paths, and emits `<TICKER>_stage<N>_critique_prompt.md` in the
ticker's Models dir. The orchestrator then spawns a Sonnet sub-agent with this
prompt + the listed artifacts as context.

Usage:
    python build_staged_critique_prompt.py <TICKER> --stage 1b
    python build_staged_critique_prompt.py <TICKER> --stage 5

Stages supported: 1b (mapping), 5 (forecast curves).
Output: `<TICKER>_stage<N>_critique_prompt.md` next to the stage check json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from project_paths import models_dir as ticker_models_dir

REPO_ROOT = Path(__file__).resolve().parent
TEMPLATES = REPO_ROOT / 'templates'


def _model_dir(ticker: str) -> Path:
    return ticker_models_dir(ticker)


def build(ticker: str, stage: str) -> Path:
    """Build the ready-to-spawn critique prompt for <ticker> + stage. Returns
    the path to the emitted prompt md.
    """
    if stage not in ('1b', '5'):
        raise ValueError(f"Unsupported stage '{stage}'. Choose: 1b, 5")

    model_dir = _model_dir(ticker)
    check_path = model_dir / f'{ticker}_stage{stage}_check.json'
    if not check_path.exists():
        raise FileNotFoundError(
            f"Stage {stage} check artifact not found at {check_path}. "
            f"Run the Stage {stage} helper first."
        )
    check_doc = json.loads(check_path.read_text(encoding='utf-8'))

    template_path = TEMPLATES / f'critique_stage{stage}_prompt.md'
    template = template_path.read_text(encoding='utf-8')

    # Substitution: ticker + check summary
    header = (
        f"# Staged critique prompt — {ticker} Stage {stage}\n\n"
        f"**Stage check pass_status**: `{check_doc.get('pass_status', '?')}`\n\n"
        f"**Generated at**: {check_doc.get('generated_at', '?')}\n\n"
        f"**Materials in model dir** (`{model_dir}`):\n"
    )

    # Stage-specific materials list
    if stage == '1b':
        materials = [
            f'{ticker}_stage1b_check.json',
            f'{ticker}_reported_structure.json',
            f'{ticker}_stage1b_value_match_trace.md',
            f'{ticker.lower()}_stage1b_value_match_maps.py',
        ]
        # The reported.json input (period varies — find via glob)
        reported_files = sorted(model_dir.glob(f'{ticker}_reported_*.json'))
        reported_files = [f for f in reported_files if 'structure' not in f.name]
        if reported_files:
            materials.append(reported_files[0].name)
    else:  # stage 5
        materials = [
            f'{ticker}_stage5_check.json',
            f'{ticker}_stage5_trace.md',
            f'{ticker.lower()}_stage5_forecast.py',
        ]

    materials_md = '\n'.join(f'  - `{m}`' for m in materials)
    header += materials_md + '\n\n---\n\n'

    out_text = header + template.replace('<TICKER>', ticker)

    out_path = model_dir / f'{ticker}_stage{stage}_critique_prompt.md'
    out_path.write_text(out_text, encoding='utf-8')
    return out_path


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('ticker', type=str.upper)
    ap.add_argument('--stage', choices=['1b', '5'], required=True)
    args = ap.parse_args()
    out = build(args.ticker, args.stage)
    print(f"[staged-critique] Wrote {out}")
    print(f"[staged-critique] Spawn a Sonnet sub-agent with this prompt + the listed materials.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
