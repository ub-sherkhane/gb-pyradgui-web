"""Radiomics extraction functions independent of the web UI."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Callable, Iterable

import pandas as pd
import SimpleITK as sitk
from radiomics import featureextractor
import pydicom


SUPPORTED_IMAGE_EXTENSIONS = (".nii.gz", ".nii", ".nrrd", ".mha", ".mhd")


@dataclass(frozen=True)
class ExtractionConfig:
    bin_width: float = 25.0
    image_types: tuple[str, ...] = ("Original", "LoG", "Wavelet")
    log_sigma: tuple[float, ...] = (1.0, 2.0, 3.0)
    resample: bool = True
    resampled_spacing: tuple[float, float, float] = (2.0, 2.0, 2.0)
    normalize: bool = False
    normalize_scale: float = 100.0


def _is_supported_image(path: Path) -> bool:
    lower = path.name.lower()
    return any(lower.endswith(ext) for ext in SUPPORTED_IMAGE_EXTENSIONS)


def find_roi_mask(mask_or_folder: str | Path, roi_name: str) -> Path:
    """Resolve a segmentation file, optionally selecting it by ROI name in a folder."""
    candidate = Path(mask_or_folder).expanduser().resolve()
    if candidate.is_file():
        if not _is_supported_image(candidate):
            raise ValueError(f"Unsupported segmentation file: {candidate}")
        return candidate
    if not candidate.is_dir():
        raise FileNotFoundError(f"Segmentation path does not exist: {candidate}")

    roi_key = re.sub(r"[^a-z0-9]+", "", roi_name.lower())
    masks = [p for p in candidate.rglob("*") if p.is_file() and _is_supported_image(p)]
    # Do not accidentally consider the input image as a mask where both are stored together.
    masks = [p for p in masks if not any(x in p.name.lower() for x in ("_image", "ct_image", "reference_image"))]
    if not masks:
        raise FileNotFoundError(f"No NIfTI/NRRD/MHA segmentation files were found in {candidate}")
    if not roi_key:
        if len(masks) == 1:
            return masks[0]
        raise ValueError("Enter an ROI name to choose one segmentation from this folder.")

    matches = [p for p in masks if roi_key in re.sub(r"[^a-z0-9]+", "", p.stem.lower())]
    if not matches:
        available = ", ".join(p.name for p in masks[:20])
        raise FileNotFoundError(
            f"No segmentation filename matched ROI '{roi_name}'. Found: {available}"
        )
    if len(matches) > 1:
        exact = [p for p in matches if re.sub(r"[^a-z0-9]+", "", p.stem.lower()) == roi_key]
        if len(exact) == 1:
            return exact[0]
        names = ", ".join(p.name for p in matches[:20])
        raise ValueError(f"ROI '{roi_name}' matched multiple segmentation files: {names}. Use a more specific ROI name.")
    return matches[0]


def inspect_labels(mask_path: str | Path) -> list[int]:
    """Return non-zero labels in a segmentation image."""
    mask = sitk.ReadImage(str(mask_path))
    stats = sitk.LabelShapeStatisticsImageFilter()
    stats.Execute(mask)
    return sorted(int(v) for v in stats.GetLabels())


def _same_geometry(image: sitk.Image, mask: sitk.Image, tol: float = 1e-5) -> bool:
    return (
        image.GetSize() == mask.GetSize()
        and all(abs(a - b) <= tol for a, b in zip(image.GetSpacing(), mask.GetSpacing()))
        and all(abs(a - b) <= tol for a, b in zip(image.GetOrigin(), mask.GetOrigin()))
        and all(abs(a - b) <= tol for a, b in zip(image.GetDirection(), mask.GetDirection()))
    )


def _prepare_extractor(config: ExtractionConfig) -> featureextractor.RadiomicsFeatureExtractor:
    settings: dict[str, object] = {"binWidth": float(config.bin_width)}
    if config.resample:
        if len(config.resampled_spacing) != 3 or any(float(v) <= 0 for v in config.resampled_spacing):
            raise ValueError("Resampled spacing must contain three positive values in millimetres.")
        settings["resampledPixelSpacing"] = [float(v) for v in config.resampled_spacing]
    if config.normalize:
        settings["normalize"] = True
        settings["normalizeScale"] = float(config.normalize_scale)

    extractor = featureextractor.RadiomicsFeatureExtractor(**settings)
    extractor.disableAllImageTypes()
    allowed = {"Original", "LoG", "Wavelet"}
    selected = [name for name in config.image_types if name in allowed]
    if not selected:
        raise ValueError("Select at least one image type: Original, LoG, or Wavelet.")
    for image_type in selected:
        if image_type == "LoG":
            if not config.log_sigma or any(float(s) <= 0 for s in config.log_sigma):
                raise ValueError("LoG sigma values must be positive.")
            extractor.enableImageTypeByName("LoG", customArgs={"sigma": [float(v) for v in config.log_sigma]})
        else:
            extractor.enableImageTypeByName(image_type)
    return extractor


def extract_one(
    image_path: str | Path,
    mask_path: str | Path,
    roi_name: str,
    label_value: int,
    output_csv: str | Path,
    config: ExtractionConfig,
    resample_mask_to_image: bool = False,
    patient_id: str | None = None,
) -> dict[str, object]:
    """Extract features for one image/mask pair and save a one-row CSV."""
    image_path = Path(image_path).expanduser().resolve()
    mask_path = Path(mask_path).expanduser().resolve()
    output_csv = Path(output_csv).expanduser().resolve()
    if not image_path.is_file():
        raise FileNotFoundError(f"Image file not found: {image_path}")
    if not mask_path.is_file():
        raise FileNotFoundError(f"Segmentation file not found: {mask_path}")
    if int(label_value) < 1:
        raise ValueError("Label value must be a positive integer. Zero is normally background.")
    if not roi_name.strip():
        raise ValueError("ROI name cannot be empty.")
    if float(config.bin_width) <= 0:
        raise ValueError("Bin width must be greater than zero.")

    image = sitk.ReadImage(str(image_path))
    mask = sitk.ReadImage(str(mask_path))
    if image.GetDimension() != 3 or mask.GetDimension() != 3:
        raise ValueError(f"Expected 3D image and segmentation; got {image.GetDimension()}D and {mask.GetDimension()}D.")
    if not _same_geometry(image, mask):
        if not resample_mask_to_image:
            raise ValueError(
                "Image and segmentation geometry do not match (size, spacing, origin, or direction). "
                "Check the files or enable 'Resample mask to image geometry' to resample with nearest-neighbour interpolation."
            )
        mask = sitk.Resample(
            mask,
            image,
            sitk.Transform(),
            sitk.sitkNearestNeighbor,
            0,
            mask.GetPixelID(),
        )

    stats = sitk.LabelShapeStatisticsImageFilter()
    stats.Execute(mask)
    labels = set(int(v) for v in stats.GetLabels())
    if int(label_value) not in labels:
        raise ValueError(f"Label {label_value} is not present in the segmentation. Available non-zero labels: {sorted(labels)}")

    extractor = _prepare_extractor(config)
    result = extractor.execute(image, mask, label=int(label_value))
    row: dict[str, object] = {
        "patient_id": patient_id or image_path.name.split(".")[0],
        "roi_name": roi_name.strip(),
        "label_value": int(label_value),
        "image_file": image_path.name,
        "segmentation_file": mask_path.name,
    }
    for key, value in result.items():
        if str(key).startswith("diagnostics_"):
            continue
        try:
            # Store plain numeric feature values only; metadata above remains explicit.
            row[str(key)] = float(value)
        except (TypeError, ValueError):
            continue

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([row]).to_csv(output_csv, index=False)
    return row


def _dicom_headers(root: Path) -> tuple[list[Path], list[Path]]:
    """Find CT DICOM objects and RTSTRUCTs recursively, tolerating extensionless files."""
    ct_files: list[Path] = []
    rtstruct_files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        # Ignore known non-DICOM formats before probing all files.
        if path.suffix.lower() in {".nii", ".gz", ".nrrd", ".mha", ".mhd", ".csv", ".txt", ".json", ".png", ".jpg", ".jpeg"}:
            continue
        try:
            ds = pydicom.dcmread(str(path), stop_before_pixels=True, force=True)
            modality = getattr(ds, "Modality", "")
            if modality == "CT" and getattr(ds, "SeriesInstanceUID", None):
                ct_files.append(path)
            elif modality == "RTSTRUCT":
                rtstruct_files.append(path)
        except Exception:
            continue
    return ct_files, rtstruct_files


def _safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return value.strip("._") or "case"


def _copy_or_link(source: Path, destination: Path) -> None:
    try:
        destination.symlink_to(source.resolve())
    except OSError:
        shutil.copy2(source, destination)


def extract_dicom_batch(
    input_root: str | Path,
    output_dir: str | Path,
    roi_name: str,
    config: ExtractionConfig,
    label_value: int = 1,
    plastimatch_executable: str = "plastimatch",
    progress_callback: Callable[[int, str], None] | None = None,
    roi_aliases: Iterable[str] | None = None,
    skip_existing: bool = False,
) -> pd.DataFrame:
    """Convert per-patient CT/RTSTRUCT data with Plastimatch and extract an ROI.

    ``roi_name`` is the preferred/canonical ROI name. ``roi_aliases`` are tried in
    order when the preferred name is not found. Completed per-case feature CSVs can
    optionally be reused to resume a batch after ROI-name mapping errors.
    """
    input_root = Path(input_root).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    exe = shutil.which(plastimatch_executable)
    if not exe:
        raise FileNotFoundError(f"Cannot find Plastimatch executable '{plastimatch_executable}' on PATH.")
    if not input_root.is_dir():
        raise FileNotFoundError(f"Input directory does not exist: {input_root}")
    if not roi_name.strip():
        raise ValueError("ROI name cannot be empty; it is used to select the generated segmentation file.")

    # Keep the preferred ROI first, then the aliases; de-duplicate case/punctuation-insensitively.
    roi_candidates: list[str] = []
    seen_roi_keys: set[str] = set()
    for candidate in [roi_name, *(roi_aliases or [])]:
        candidate = str(candidate).strip()
        candidate_key = re.sub(r"[^a-z0-9]+", "", candidate.lower())
        if candidate and candidate_key and candidate_key not in seen_roi_keys:
            roi_candidates.append(candidate)
            seen_roi_keys.add(candidate_key)
    if not roi_candidates:
        raise ValueError("Enter at least one ROI name or alias.")

    child_dirs = [p for p in input_root.iterdir() if p.is_dir()]
    # Identify whether top-level folders each represent patients. The root itself may
    # also be a single study with CT/RTSTRUCT files nested in modality subfolders.
    child_dirs_with_dicom: list[Path] = []
    child_dirs_with_pair: list[Path] = []
    for child in child_dirs:
        child_ct, child_rt = _dicom_headers(child)
        if child_ct or child_rt:
            child_dirs_with_dicom.append(child)
        if child_ct and child_rt:
            child_dirs_with_pair.append(child)
    if child_dirs_with_pair:
        patients = child_dirs_with_dicom
    else:
        root_ct, root_rt = _dicom_headers(input_root)
        patients = [input_root] if root_ct and root_rt else []
    if not patients:
        raise ValueError("No patient subfolders containing both CT and RTSTRUCT DICOM data were found.")

    all_rows: list[dict[str, object]] = []
    failures: list[str] = []
    output_dir.mkdir(parents=True, exist_ok=True)
    error_report = output_dir / "extraction_errors.csv"
    # Do not accidentally show a stale error report after a later successful rerun.
    if error_report.exists():
        error_report.unlink()

    metadata_columns = {
        "patient_id", "roi_name", "roi_name_matched", "label_value",
        "image_file", "segmentation_file", "case_status",
    }

    for index, patient_dir in enumerate(patients, start=1):
        if progress_callback:
            progress_callback(int((index - 1) * 100 / len(patients)), f"Scanning {patient_dir.name} ({index}/{len(patients)})")
        case_name = _safe_name(patient_dir.name)
        case_out = output_dir / case_name
        existing_csv = case_out / f"{case_name}_{_safe_name(roi_name)}_features.csv"

        # Resume mode: retain successful prior results and retry only cases without a
        # completed per-patient feature table. Use only if extraction settings are unchanged.
        if skip_existing and existing_csv.is_file():
            try:
                existing_frame = pd.read_csv(existing_csv)
                feature_columns = [c for c in existing_frame.columns if c not in metadata_columns]
                if not existing_frame.empty and feature_columns:
                    row = existing_frame.iloc[0].to_dict()
                    row["case_status"] = "success (reused existing features)"
                    row.setdefault("roi_name_matched", "Not recorded (reused prior result)")
                    all_rows.append(row)
                    if progress_callback:
                        progress_callback(
                            int(index * 100 / len(patients)),
                            f"Reusing existing result for {patient_dir.name} ({index}/{len(patients)})",
                        )
                    continue
            except Exception:
                # Invalid/stale output is not trusted; process the case again below.
                pass

        try:
            case_out.mkdir(parents=True, exist_ok=True)
            image_out = case_out / f"{case_name}_image.nrrd"
            mask_dir = case_out / "segmentations"
            mask_dir.mkdir(exist_ok=True)

            # If the earlier run already converted this patient but failed at ROI
            # matching, reuse the converted image/masks and retry matching aliases only.
            existing_masks = [
                p for p in mask_dir.iterdir()
                if p.is_file() and _is_supported_image(p) and p.name.lower() != "all_structures.nrrd"
            ]
            reuse_conversion = image_out.is_file() and bool(existing_masks)

            if not reuse_conversion:
                ct_files, rt_files = _dicom_headers(patient_dir)
                if not ct_files:
                    raise ValueError("No CT DICOM slices found")
                if not rt_files:
                    raise ValueError("No RTSTRUCT DICOM found")
                if len(rt_files) > 1:
                    raise ValueError(f"Found {len(rt_files)} RTSTRUCT files; use one study per patient folder or separate the studies.")

                # Select the CT series with the largest number of slices.
                series: dict[str, list[Path]] = {}
                for file in ct_files:
                    try:
                        ds = pydicom.dcmread(str(file), stop_before_pixels=True, force=True)
                        uid = str(ds.SeriesInstanceUID)
                        series.setdefault(uid, []).append(file)
                    except Exception:
                        continue
                if not series:
                    raise ValueError("Could not identify a CT series")
                selected_uid, selected_ct = max(series.items(), key=lambda item: len(item[1]))

                with tempfile.TemporaryDirectory(prefix="pyradgui_ct_") as temp_name:
                    staged_ct = Path(temp_name) / "ct"
                    staged_ct.mkdir()
                    for j, file in enumerate(selected_ct, start=1):
                        _copy_or_link(file, staged_ct / f"slice_{j:05d}.dcm")
                    image_command = [exe, "convert", "--input", str(staged_ct), "--algorithm", "itk", "--output-img", str(image_out)]
                    im_proc = subprocess.run(image_command, capture_output=True, text=True, check=False)
                    if im_proc.returncode != 0 or not image_out.exists():
                        raise RuntimeError(f"CT conversion failed: {(im_proc.stderr or im_proc.stdout)[-1500:]}")

                    rtstruct_path = rt_files[0]
                    all_mask = mask_dir / "all_structures.nrrd"
                    structure_list = mask_dir / "structures.txt"
                    prefix = mask_dir / f"{case_name}_roi"
                    rt_command = [
                        exe, "convert", "--algorithm", "itk", "--input", str(rtstruct_path),
                        "--output-ss-img", str(all_mask), "--output-ss-list", str(structure_list),
                        "--referenced-ct", str(staged_ct), "--output-prefix", str(prefix), "--prefix-format", "nrrd",
                    ]
                    rt_proc = subprocess.run(rt_command, capture_output=True, text=True, check=False)
                    if rt_proc.returncode != 0:
                        raise RuntimeError(f"RTSTRUCT conversion failed: {(rt_proc.stderr or rt_proc.stdout)[-1500:]}")

            mask_path: Path | None = None
            matched_roi_name: str | None = None
            match_errors: list[str] = []
            for candidate in roi_candidates:
                try:
                    mask_path = find_roi_mask(mask_dir, candidate)
                    matched_roi_name = candidate
                    break
                except (FileNotFoundError, ValueError) as error:
                    match_errors.append(f"{candidate}: {error}")

            if mask_path is None or matched_roi_name is None:
                list_hint = mask_dir / "structures.txt"
                hint = f" Structure list: {list_hint}" if list_hint.exists() else ""
                raise ValueError(
                    f"Could not resolve requested ROI '{roi_name}'. Tried names: {', '.join(roi_candidates)}. "
                    + " | ".join(match_errors)
                    + hint
                )

            row = extract_one(
                image_out, mask_path, roi_name, label_value,
                case_out / f"{case_name}_{_safe_name(roi_name)}_features.csv",
                config=config,
                resample_mask_to_image=False,
                patient_id=case_name,
            )
            row["roi_name_matched"] = matched_roi_name
            row["case_status"] = "success"
            all_rows.append(row)
        except Exception as error:
            failures.append(f"{patient_dir.name}: {error}")
        if progress_callback:
            progress_callback(int(index * 100 / len(patients)), f"Finished {patient_dir.name} ({index}/{len(patients)})")

    if all_rows:
        combined = pd.DataFrame(all_rows)
        combined_path = output_dir / "radiomics_features.csv"
        combined.to_csv(combined_path, index=False)
    else:
        combined = pd.DataFrame()
        combined_path = output_dir / "radiomics_features.csv"
        if combined_path.exists():
            combined_path.unlink()
    if failures:
        pd.DataFrame({"error": failures}).to_csv(error_report, index=False)
    return combined
