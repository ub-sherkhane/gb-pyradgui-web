# PyRadGUI Web

<img width="1815" height="912" alt="image" src="https://github.com/user-attachments/assets/419caa39-4a65-4cc5-b1a1-91602c1d3f9d" />

A modern web-based radiomics extraction and analysis platform for medical imaging research.

## Features

- **Radiomics extraction:** Extract radiomic features from CT, MRI and PET images.
- **DICOM batch processing:** Process DICOM images and RTSTRUCT segmentations.
- **ROI selection:** Select segmentation regions and configure ROI names.
- **Configurable extraction:** Original, LoG and Wavelet image filters, bin width, normalization and resampling.
- **Feature analysis:** Spearman correlation filtering and feature scaling.
- **Machine learning:** Classification and regression models.
- **Export:** Download extracted radiomics features as CSV files.

## Installation

Python 3.10 or 3.11 is recommended.

Create and activate a virtual environment:

**Windows (PowerShell)**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

Install PyRadGUI Web:

```bash
python -m pip install pyradgui-web==2.0.0a2
```

Install Plastimatch for DICOM and RTSTRUCT batch processing:

```bash
python -m pip install plastimatch==1.10.0
```

## Run the application

```bash
pyradgui-web
```

Open your browser:

http://127.0.0.1:8501

## Requirements

- Python 3.10 or 3.11
- PyRadGUI Web 2.0.0a2
- Plastimatch 1.10.0 (for DICOM batch processing)
- Supported medical image and segmentation files

## License

Apache License 2.0.

## Authors

**Umesh Sherkhane , AK Jha**

Original project: [Bionic-TMH/PyRadGUI](https://github.com/Bionic-TMH/PyRadGUI)

---

*PyRadGUI Web is research software and is not a medical device. Validate image processing, extracted features and analysis results before using them in research or clinical workflows.*
