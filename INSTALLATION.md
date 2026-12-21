# Installation and first-run guide

PyRadGUI Web is distributed as a Python package named `pyradgui-web`. It exposes the `pyradgui-web` command, which starts the local Streamlit application.

## Compatibility target for this alpha

- Python 3.10 or 3.11, 64-bit.
- Linux is the initial installation target. Windows/macOS package metadata and platform builds need separate end-to-end validation.
- Plastimatch is an optional, separately installed native executable for DICOM + RTSTRUCT conversion. It is not installed by pip.

Python 3.12 and newer (including 3.13) are not supported by this alpha package.

## Clean installation in a virtual environment

Create and activate a new virtual environment first. On Linux:

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
```

### PyRadiomics build prerequisite

PyRadiomics 3.0.1 imports NumPy during its source-build setup. On Python versions where a prebuilt wheel is unavailable, install NumPy and Cython first, then build/install PyRadiomics without build isolation:

```bash
python -m pip install "numpy>=1.24,<2" Cython
python -m pip install --no-build-isolation "pyradiomics==3.0.1"
```

Then install PyRadGUI Web from PyPI (after the project has been published):

```bash
python -m pip install pyradgui-web
```

Start the app:

```bash
pyradgui-web
```

Open `http://127.0.0.1:8501`. Stop the server with Ctrl+C.

## Install the local source checkout (maintainers/developers)

```bash
python -m pip install --upgrade pip setuptools wheel
python -m pip install "numpy>=1.24,<2" Cython
python -m pip install --no-build-isolation "pyradiomics==3.0.1"
python -m pip install --no-deps .
```

For development tools and tests:

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

## Windows (experimental)

Install Python 3.11 (64-bit) alongside any existing Python installation, then open PowerShell in the source folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
.\run_pyradgui.bat
```

The installer prefers Python 3.11 and falls back to Python 3.10. PyRadiomics has native C extensions. If its source build fails, install Visual Studio Build Tools with the **Desktop development with C++** workload and rerun the installer. Windows has not yet been end-to-end validated for this alpha. Your existing Python 3.13 can remain installed, but this release does not support it.

## DICOM/RTSTRUCT support

Install Plastimatch separately for your operating system and ensure `plastimatch` is on `PATH`. Check it with:

```bash
plastimatch --version
```

Image + mask extraction from already converted files does not need Plastimatch.

## Important

A successful package build or installation does not validate radiomics values. Before research use, compare extraction results with a known-good PyRadiomics environment using identical images, masks, settings, geometry and software versions. This is research software, not a medical device.
