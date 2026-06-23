# AnchorBreak

Semi-autonomous ML research agent comparing a **Greedy Baseline** vs **AnchorBreak** (hypothesis diversity + counter-hypotheses) on a bounded mock benchmark.

## Setup

```bash
bash scripts/setup.sh
source .venv/bin/activate
pytest -q
python scripts/validate_bounded_mock.py
```

## Usage

```bash
# Inspect task (no LLM)
anchorbreak inspect --config configs/mock_task.yaml

# Mock LLM (no API key)
anchorbreak baseline --config configs/baseline.yaml --mock-llm
anchorbreak run --config configs/anchorbreak.yaml --mock-llm

# Live Gemini comparison
export GEMINI_API_KEY="..."
bash scripts/run_bounded_mock_comparison.sh
```

## Layout

| Path | Role |
|------|------|
| `src/anchorbreak/` | Core package |
| `configs/` | YAML configs |
| `mock_benchmark/` | Active bounded benchmark |
| `mock_benchmark_legacy/` | Legacy reward-hacking artifact |
| `tests/` | Pytest suite |
| `scripts/` | Setup, validation, comparison |
| `prompts/` | LLM prompt templates |

API keys: copy `configs/secrets.env.example` to `~/.config/anchorbreak/secrets.env` or set `GEMINI_API_KEY` in the environment. Never commit keys.

See `docs/REPRODUCIBILITY.md` for full reproduction steps.
