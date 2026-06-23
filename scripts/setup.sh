#!/usr/bin/env bash
# One-time local development setup.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

PYTHON="${PYTHON:-python3}"
if ! command -v "${PYTHON}" >/dev/null 2>&1; then
  echo "ERROR: python3 not found." >&2
  exit 1
fi

echo "Using: $("${PYTHON}" --version)"

if [[ ! -d .venv ]]; then
  "${PYTHON}" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[llm,dev]"

SECRETS_DIR="${HOME}/.config/anchorbreak"
mkdir -p "${SECRETS_DIR}"
if [[ ! -f "${SECRETS_DIR}/secrets.env" ]]; then
  cp configs/secrets.env.example "${SECRETS_DIR}/secrets.env"
  echo "Created ${SECRETS_DIR}/secrets.env — add your GEMINI_API_KEY before LLM runs."
fi

echo ""
echo "Setup complete. Next steps:"
echo "  source .venv/bin/activate"
echo "  pytest -q"
echo "  python scripts/validate_bounded_mock.py"
echo ""
echo "For LLM runs, export GEMINI_API_KEY or edit ${SECRETS_DIR}/secrets.env"
