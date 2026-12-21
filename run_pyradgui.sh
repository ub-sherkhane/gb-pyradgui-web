#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

if [[ ! -x ".venv/bin/python" ]]; then
    echo "PyRadGUI Web environment not found. Run ./install_ubuntu.sh first."
    exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate
exec python -m streamlit run pyradgui_web/app.py \
    --server.address 127.0.0.1 \
    --server.port 8501
