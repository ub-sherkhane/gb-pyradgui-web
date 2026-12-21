# Recovery and packaging notes

PyRadGUI Web was reconstructed from the saved modernization archive and later saved ROI-alias application/engine files. This is a source-code recovery, not a disk image or backup of the unavailable workstation.

Included:
- Streamlit front end, analysis engine and radiomics extraction engine.
- ROI aliases, batch ETA/progress, successful-case reuse and the local native folder picker.
- Application logo, example feature table, unit tests and package metadata.
- Ubuntu and experimental Windows setup/launcher scripts.

Not included:
- The old workstation's virtual environment, exact pip freeze, OS packages, Plastimatch binary, or GPU/driver configuration.
- Patient data, DICOM studies, segmentations, extraction outputs, credentials or account configuration.

Packaging release in this archive: `pyradgui-web` version `2.0.0a2`.

Validation performed for this packaging pass:
- Python source compilation: passed.
- Existing unit tests: 2 passed.
- Wheel build: passed on the packaging host using `--ignore-requires-python` because the packaging host is Python 3.13 while this alpha intentionally declares Python 3.10/3.11 only.
- Wheel contents: checked for app, extraction/analysis engines, CLI and logo asset.
- Full dependency installation and end-to-end radiomics extraction: not verified in this packaging environment. Validate on clean Python 3.10/3.11 environments and compare extracted features to a known-good baseline before research use.

PyRadiomics 3.0.1 has a native-extension build prerequisite: on environments requiring a source build, install NumPy and Cython first and install PyRadiomics with build isolation disabled. See `INSTALLATION.md`. Plastimatch remains a separate optional executable required for DICOM/RTSTRUCT conversion.
