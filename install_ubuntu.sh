#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

PYTHON_BIN=""
for candidate in python3.10 python3.11; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PYTHON_BIN="$candidate"
        break
    fi
done

if [[ -z "$PYTHON_BIN" ]]; then
    echo "ERROR: Python 3.10 or 3.11 was not found."
    echo "Install Python 3.10/3.11 and its venv package, then rerun this script."
    echo "On Ubuntu, the package names depend on your release; for example:"
    echo "  sudo apt update"
    echo "  sudo apt install python3.10 python3.10-venv python3-tk"
    exit 1
fi

if ! "$PYTHON_BIN" -c 'import venv' >/dev/null 2>&1; then
    echo "ERROR: The venv module is missing for $PYTHON_BIN."
    echo "Install the matching python venv package (for example python3.10-venv)."
    exit 1
fi

if [[ ! -x ".venv/bin/python" ]]; then
    echo "Creating virtual environment with $PYTHON_BIN..."
    "$PYTHON_BIN" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel

# PyRadiomics 3.0.1 may fail in isolated builds when NumPy is not visible to
# its build process. Install its build prerequisites first and disable isolation.
python -m pip install "numpy>=1.24,<2" Cython
python -m pip install --no-build-isolation "pyradiomics==3.0.1"

# Install the remaining runtime dependencies and the local package/CLI.
python -m pip install -r requirements.txt
python -m pip install --no-deps -e .

python -m compileall -q pyradgui_web

if ! python -c 'import tkinter' >/dev/null 2>&1; then
    echo "NOTE: tkinter is not available. The Browse button may not work; manual path entry remains available."
fi

if ! command -v plastimatch >/dev/null 2>&1; then
    echo "NOTE: Plastimatch was not found. Image + mask extraction works, but DICOM/RTSTRUCT batch mode needs Plastimatch installed separately."
else
    echo "Plastimatch: $(plastimatch --version 2>&1 | head -n 1)"
fi

echo
echo "PyRadGUI Web setup completed. Start it with: ./run_pyradgui.sh"
