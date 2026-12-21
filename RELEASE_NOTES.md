# PyRadGUI Web 2.0.0a2 — packaging alpha

## Packaging changes

- Renamed the Python distribution from `pyradgui-modern` to `pyradgui-web`.
- Set package version to `2.0.0a2`.
- Defined the `pyradgui-web` console command and resolved the app file relative to the installed package path.
- Added package-data configuration so the logo is included in wheels and source distributions.
- Added Windows PowerShell setup and `.bat` launch scripts (experimental; requires Python 3.10 and may require Microsoft C++ Build Tools to compile PyRadiomics).
- Added installation and PyPI publishing instructions, GitHub workflows, and package smoke tests.

## Validation in this build session

- Python compilation passed.
- Unit tests: 5 passed.
- Wheel build passed.
- Source distribution build passed.
- Wheel built from the source distribution passed.
- Fresh virtual-environment wheel smoke test passed for metadata, version, console entry point and logo asset.

The packaging host is Python 3.13. This release intentionally declares `Requires-Python >=3.10,<3.12`; the wheel build used an override only to validate package construction. The wheel was not certified as runnable on Python 3.13.

## Not yet completed

- Full runtime dependency installation on clean Python 3.10/3.11 systems.
- End-to-end radiomics extraction against reference CT/mask data.
- Windows runtime and DICOM/RTSTRUCT batch validation.
- Confirmation that `pyradgui-web` is available to claim on PyPI.
- GitHub remote repository creation or PyPI upload.

See `INSTALLATION.md`, `PUBLISH_TO_GITHUB.md` and `PUBLISH_TO_PYPI.md` before release.
