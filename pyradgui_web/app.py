"""Streamlit front end for PyRadGUI Web."""
from __future__ import annotations

from pathlib import Path
import io
import json
import re
import tempfile
import time

import joblib
import pandas as pd
import plotly.express as px
import plotly.figure_factory as ff
import streamlit as st

from pyradgui_web import __version__
from pyradgui_web.analysis_engine import train_baseline_model
from pyradgui_web.radiomics_engine import (
    ExtractionConfig,
    extract_dicom_batch,
    extract_one,
    find_roi_mask,
    inspect_labels,
)


st.set_page_config(page_title="PyRadGUI Web", page_icon="🧬", layout="wide")
LOGO_PATH = Path(__file__).parent / "assets" / "PyRadGUI Web Radiomics Logo.png"
logo_col, info_col = st.columns([1, 3], vertical_alignment="center")

with logo_col:
    if LOGO_PATH.exists():
        st.image(str(LOGO_PATH), width=280)

with info_col:
    st.markdown("### Radiomics extraction and analysis platform")
    st.markdown("### Developed by Umesh Sherkhane")
    st.caption("Image processing · Feature selection · Machine learning")

# st.title("PyRadGUI Web")
#st.markdown("### Developed by Umesh Sherkhane")
#st.caption(f"Radiomics extraction and baseline analysis · {__version__} · local-first research utility")


st.info(
    "Patient images and feature tables are processed by this Python server. Run locally on a trusted computer; "
    "do not expose the app to the public internet without adding authentication, access controls, and a clinical data governance review."
)


def _browse_for_folder(state_key: str, title: str) -> None:
    """Open a native folder picker on the computer running this app.

    Intended for a locally hosted Streamlit app with a desktop display.
    For a remotely hosted deployment, use a browser-based upload workflow instead.
    """
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass

        try:
            root.update()
            selected_folder = filedialog.askdirectory(
                parent=root,
                title=title,
                mustexist=True,
            )
        finally:
            root.destroy()

        if selected_folder:
            st.session_state[state_key] = selected_folder
        st.session_state.pop("folder_picker_error", None)
    except Exception as exc:
        st.session_state["folder_picker_error"] = (
            f"Could not open the folder picker: {exc}. "
            "You can still enter the path manually."
        )


def safe_filename(text: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", text.strip())
    return value.strip("._") or "case"


def _write_upload(uploaded, tempdir: str, fallback_name: str) -> Path | None:
    if uploaded is None:
        return None
    name = Path(uploaded.name).name or fallback_name
    target = Path(tempdir) / name
    target.write_bytes(uploaded.getvalue())
    return target


def _display_feature_results(rows: list[dict[str, object]], output_file: Path | None = None) -> None:
    if not rows:
        return
    frame = pd.DataFrame(rows)
    st.success(f"Extraction complete: {len(frame)} case(s).")
    st.dataframe(frame, use_container_width=True)
    csv_bytes = frame.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download feature table (CSV)",
        data=csv_bytes,
        file_name=output_file.name if output_file else "radiomics_features.csv",
        mime="text/csv",
    )
    if output_file and output_file.exists():
        st.caption(f"Saved to: `{output_file}`")


def render_extraction_tab() -> None:
    st.subheader("Feature extraction")
    st.write("Choose preconverted 3D image/segmentation files, or batch-convert DICOM + RTSTRUCT studies using Plastimatch.")
    mode = st.radio(
        "Input workflow",
        ["Image + segmentation files", "Batch DICOM + RTSTRUCT (Plastimatch)"],
        horizontal=True,
    )

    with st.expander("Radiomics settings", expanded=True):
        c1, c2 = st.columns(2)
        with c1:
            bin_width = st.number_input("Bin width", min_value=0.1, max_value=1000.0, value=25.0, step=1.0)
            image_type_options = ["Original", "LoG", "Wavelet"]
            image_types = st.multiselect("Image types", image_type_options, default=image_type_options)
            normalize = st.checkbox("Normalize intensity before feature extraction", value=False)
            normalize_scale = st.number_input("Normalization scale", min_value=0.1, value=100.0, step=10.0, disabled=not normalize)
        with c2:
            resample = st.checkbox("Resample image to isotropic/custom spacing", value=True)
            spacing_cols = st.columns(3)
            sx = spacing_cols[0].number_input("Spacing X (mm)", min_value=0.1, value=2.0, step=0.1, disabled=not resample)
            sy = spacing_cols[1].number_input("Spacing Y (mm)", min_value=0.1, value=2.0, step=0.1, disabled=not resample)
            sz = spacing_cols[2].number_input("Spacing Z (mm)", min_value=0.1, value=2.0, step=0.1, disabled=not resample)
            sigma_text = st.text_input("LoG sigma values (mm; comma-separated)", value="1,2,3", disabled="LoG" not in image_types)
        st.caption("The 'All' legacy option is represented by selecting Original, LoG, and Wavelet together.")

    try:
        sigmas = tuple(float(x.strip()) for x in sigma_text.split(",") if x.strip()) if "LoG" in image_types else (1.0, 2.0, 3.0)
        config = ExtractionConfig(
            bin_width=float(bin_width),
            image_types=tuple(image_types),
            log_sigma=sigmas,
            resample=bool(resample),
            resampled_spacing=(float(sx), float(sy), float(sz)),
            normalize=bool(normalize),
            normalize_scale=float(normalize_scale),
        )
    except Exception as exc:
        st.error(f"Invalid radiomics settings: {exc}")
        return

    output_dir_text = st.text_input("Output folder on this server", value=str(Path.cwd() / "pyradgui_output"))
    roi_name = st.text_input("ROI name", value="GTV-1", help="Used to select a segmentation file by filename during folder/batch workflows and recorded in the feature table.")

    if mode == "Image + segmentation files":
        st.markdown("#### Image and segmentation")
        st.caption("Use file paths visible to the machine running PyRadGUI, or upload a single image and segmentation from your browser. Supported formats: NIfTI, NRRD, MHA/MHD.")
        a, b = st.columns(2)
        with a:
            image_path_text = st.text_input("Image file path (optional when uploading)", value="")
            image_upload = st.file_uploader("Or upload image", type=["nii", "nrrd", "mha", "mhd", "gz"], key="image_upload")
        with b:
            mask_path_text = st.text_input("Segmentation file OR folder of ROI NRRDs", value="")
            mask_upload = st.file_uploader("Or upload segmentation", type=["nii", "nrrd", "mha", "mhd", "gz"], key="mask_upload")
        label_value = st.number_input("Label value inside selected segmentation", min_value=1, value=1, step=1)
        resample_mask = st.checkbox("Resample mask to image geometry with nearest-neighbour interpolation if geometry differs", value=False)
        patient_id = st.text_input("Patient / case ID", value="case_001")

        if mask_path_text.strip() and Path(mask_path_text).expanduser().exists() and Path(mask_path_text).expanduser().is_dir():
            try:
                resolved = find_roi_mask(mask_path_text, roi_name)
                st.caption(f"ROI filename mapping: `{roi_name}` → `{resolved.name}`")
                available = inspect_labels(resolved)
                st.caption(f"Non-zero labels in selected mask: {available}")
            except Exception as exc:
                st.caption(f"ROI folder mapping: {exc}")

        if st.button("Run radiomics extraction", type="primary", key="run_single"):
            if not image_upload and not image_path_text.strip():
                st.error("Provide an image path or upload an image file.")
                return
            if not mask_upload and not mask_path_text.strip():
                st.error("Provide a segmentation file/folder path or upload a segmentation.")
                return
            if not roi_name.strip():
                st.error("ROI name is required.")
                return
            output_dir = Path(output_dir_text).expanduser().resolve()
            output_dir.mkdir(parents=True, exist_ok=True)
            try:
                with tempfile.TemporaryDirectory(prefix="pyradgui_uploads_") as tempdir:
                    image_file = _write_upload(image_upload, tempdir, "image.nrrd") if image_upload else Path(image_path_text).expanduser().resolve()
                    mask_file = _write_upload(mask_upload, tempdir, "segmentation.nrrd") if mask_upload else find_roi_mask(mask_path_text, roi_name)
                    if image_file is None or not Path(image_file).is_file():
                        raise FileNotFoundError(f"Image file not found: {image_file}")
                    output_csv = output_dir / f"{safe_filename(patient_id)}_{safe_filename(roi_name)}_features.csv"
                    with st.spinner("Extracting radiomic features…"):
                        row = extract_one(
                            image_file,
                            mask_file,
                            roi_name,
                            int(label_value),
                            output_csv,
                            config,
                            resample_mask_to_image=resample_mask,
                            patient_id=patient_id.strip() or "case_001",
                        )
                _display_feature_results([row], output_csv)
            except Exception as exc:
                st.error(f"Extraction failed: {exc}")

    else:
        st.markdown("#### DICOM batch input")
        st.caption("Expected layout: input root / patient folder / CT series + one RTSTRUCT. The original DICOM files are not changed. Plastimatch must be installed separately and available on PATH.")
        folder_col, browse_col = st.columns([6, 1])
        with folder_col:
            dicom_root = st.text_input(
                "Root folder containing patient folders",
                value="",
                key="dicom_root",
                placeholder="/path/to/patient_folders",
                help="Select the parent directory containing one folder per patient.",
            )
        with browse_col:
            st.button(
                "Browse…",
                key="browse_dicom_root",
                use_container_width=True,
                on_click=_browse_for_folder,
                args=(
                    "dicom_root",
                    "Select root folder containing patient folders",
                ),
            )
        if st.session_state.get("folder_picker_error"):
            st.warning(st.session_state["folder_picker_error"])

        batch_roi_aliases_text = st.text_input(
            "Alternative ROI names (comma-separated)",
            value="GTVp",
            key="batch_roi_aliases",
            help="The main ROI name above is tried first. Alternatives are tried for patients whose structure uses another name, e.g. GTV pri, GTVp.",
        )
        roi_aliases = [name.strip() for name in re.split(r"[,;\n]+", batch_roi_aliases_text) if name.strip()]
        reuse_existing = st.checkbox(
            "Reuse cases already extracted successfully",
            value=True,
            key="batch_reuse_existing",
            help="Skips patient feature CSVs that already exist in the output folder and retries cases that failed before producing a CSV. Use only if the previous extraction settings are unchanged.",
        )
        label_value = st.number_input("Label value for each generated ROI mask", min_value=1, value=1, step=1, key="batch_label_value")
        plastimatch_name = st.text_input("Plastimatch executable", value="plastimatch")
        if st.button("Run batch conversion + extraction", type="primary", key="run_batch"):
            if not dicom_root.strip():
                st.error("Enter the DICOM root folder path.")
                return
            progress_bar = st.progress(0)
            status = st.empty()
            started_at = time.monotonic()

            def format_duration(seconds: float) -> str:
                seconds = max(0, int(seconds))
                hours, remainder = divmod(seconds, 3600)
                minutes, secs = divmod(remainder, 60)
                if hours:
                    return f"{hours:d}h {minutes:02d}m {secs:02d}s"
                if minutes:
                    return f"{minutes:d}m {secs:02d}s"
                return f"{secs:d}s"

            def on_progress(value: int, message: str) -> None:
                percent = max(0, min(100, int(value)))
                elapsed = time.monotonic() - started_at
                progress_bar.progress(percent)

                if percent >= 100:
                    eta_text = "Estimated time remaining: 0s"
                elif percent > 0:
                    remaining = elapsed * (100 - percent) / percent
                    eta_text = f"Estimated time remaining: {format_duration(remaining)}"
                else:
                    eta_text = "Estimated time remaining: calculating after first patient"

                status.markdown(
                    f"**{message}**  \n"
                    f"Progress: **{percent}%** · Elapsed: **{format_duration(elapsed)}** · "
                    f"{eta_text}"
                )
            try:
                with st.spinner("Processing DICOM studies…"):
                    frame = extract_dicom_batch(
                        dicom_root,
                        output_dir_text,
                        roi_name,
                        config,
                        label_value=int(label_value),
                        plastimatch_executable=plastimatch_name.strip() or "plastimatch",
                        progress_callback=on_progress,
                        roi_aliases=roi_aliases,
                        skip_existing=bool(reuse_existing),
                    )
                out_path = Path(output_dir_text).expanduser().resolve() / "radiomics_features.csv"
                st.success(f"Finished. {len(frame)} patient(s) extracted successfully.")
                st.dataframe(frame, use_container_width=True)
                st.download_button("Download combined feature table (CSV)", frame.to_csv(index=False).encode("utf-8"), "radiomics_features.csv", "text/csv")
                st.caption(f"Saved to: `{out_path}`")
                error_path = Path(output_dir_text).expanduser().resolve() / "extraction_errors.csv"
                if error_path.exists():
                    errors = pd.read_csv(error_path)
                    with st.expander(f"Cases with errors ({len(errors)})"):
                        st.dataframe(errors, use_container_width=True)
            except Exception as exc:
                st.error(f"Batch extraction failed: {exc}")
                progress_bar.progress(100)


def render_analysis_tab() -> None:
    st.subheader("Radiomics analysis")
    st.write("Upload a patient-level feature table, choose a target, set Spearman filtering and scaling, then evaluate a baseline ML model.")
    st.warning("For an honest estimate, Spearman filtering, imputation, and scaling are fitted on the training split only. Use independent external validation for publication-grade performance estimates.")
    uploaded = st.file_uploader("Upload feature table (CSV)", type=["csv"], key="analysis_csv")
    if uploaded is None:
        st.caption("Tip: use the CSV created in the Extraction tab, then combine one row per patient with your clinical outcome column.")
        return
    try:
        data = pd.read_csv(uploaded)
    except Exception as exc:
        st.error(f"Could not read CSV: {exc}")
        return
    if data.empty:
        st.error("The CSV has no rows.")
        return
    st.write(f"Dataset: **{len(data)} rows × {len(data.columns)} columns**")
    with st.expander("Preview feature table"):
        st.dataframe(data.head(20), use_container_width=True)

    target_options = ["-- choose target --"] + list(data.columns)
    target_candidates = {"response", "outcome", "target", "class", "label", "responder", "response_class", "responder_status", "statusprimary"}
    matching_targets = [col for col in data.columns if col.lower() in target_candidates]
    target_default_index = target_options.index(matching_targets[0]) if matching_targets else 0
    c1, c2, c3 = st.columns(3)
    with c1:
        target_choice = st.selectbox("Target / outcome column", target_options, index=target_default_index)
        id_options = ["(none)"] + [col for col in data.columns if col.lower() in {"patient_id", "patientid", "case_id", "subject_id", "id"}]
        id_col = st.selectbox("Patient ID column (excluded from features)", id_options, index=1 if len(id_options) > 1 else 0)
    with c2:
        task = st.selectbox("ML task", ["classification", "regression"])
        model_options = ["Logistic regression", "Random forest", "Support vector machine (RBF)"] if task == "classification" else ["Linear regression", "Ridge regression", "Random forest regressor"]
        model_name = st.selectbox("Model", model_options)
    with c3:
        scaler_name = st.selectbox("Feature scaling", ["StandardScaler", "RobustScaler", "MinMaxScaler", "None"], index=0)
        test_size = st.slider("Test set (%)", min_value=10, max_value=50, value=20, step=5) / 100.0

    if target_choice == "-- choose target --":
        st.warning("Choose the clinical/outcome target column before selecting features or training a model. Extraction-only CSVs do not contain an outcome by default.")
        return
    target = target_choice

    numeric_candidates = [
        col for col in data.select_dtypes(include="number").columns
        if col != target and col != id_col and col.lower() not in {"label_value"}
    ]
    # If numeric target is selected, exclude it; metadata columns and patient identifiers are not model inputs.
    numeric_candidates = [c for c in numeric_candidates if c != target]
    selected_features = st.multiselect(
        "Numeric radiomic features to consider",
        numeric_candidates,
        default=numeric_candidates,
        help="Non-numeric metadata is excluded. Remove outcome-derived variables or leakage-prone fields before training.",
    )
    c4, c5 = st.columns([2, 1])
    with c4:
        spearman_threshold = st.slider("Maximum absolute Spearman correlation (drop one above this threshold)", min_value=0.50, max_value=1.00, value=0.90, step=0.01)
    with c5:
        random_state = st.number_input("Random seed", min_value=0, max_value=999999, value=42, step=1)

    if st.button("Train and evaluate baseline model", type="primary"):
        if not selected_features:
            st.error("Select at least one numeric feature.")
            return
        try:
            with st.spinner("Splitting data, selecting features on the training split, and fitting model…"):
                result = train_baseline_model(
                    data=data,
                    feature_columns=selected_features,
                    target_column=target,
                    task=task,
                    model_name=model_name,
                    scaler_name=scaler_name,
                    spearman_threshold=float(spearman_threshold),
                    test_size=float(test_size),
                    random_state=int(random_state),
                )
            st.success("Model training and held-out evaluation complete.")
            metrics = result.metrics
            metric_cols = st.columns(4)
            if task == "classification":
                metric_cols[0].metric("Accuracy", f"{metrics['accuracy']:.3f}")
                metric_cols[1].metric("Balanced accuracy", f"{metrics['balanced_accuracy']:.3f}")
                metric_cols[2].metric("Weighted F1", f"{metrics['f1_weighted']:.3f}")
                metric_cols[3].metric("ROC AUC", f"{metrics['roc_auc']:.3f}" if "roc_auc" in metrics else "Not available")
            else:
                metric_cols[0].metric("MAE", f"{metrics['mae']:.3f}")
                metric_cols[1].metric("RMSE", f"{metrics['rmse']:.3f}")
                metric_cols[2].metric("R²", f"{metrics['r2']:.3f}")
                metric_cols[3].metric("Test samples", str(metrics["n_test"]))
            st.caption(f"Used {metrics['n_train']} training samples and {metrics['n_test']} held-out test samples.")

            left, right = st.columns(2)
            with left:
                st.markdown("#### Selected features")
                st.write(f"Kept {len(result.feature_names)} feature(s).")
                st.dataframe(pd.DataFrame({"selected_feature": result.feature_names}), use_container_width=True)
            with right:
                st.markdown("#### Removed by Spearman filter")
                if result.dropped_features:
                    st.dataframe(pd.DataFrame({"removed_feature": result.dropped_features}), use_container_width=True)
                else:
                    st.write("No features exceeded the selected threshold in the training split.")

            if not result.importance.empty:
                st.markdown("#### Permutation importance on held-out test split")
                st.dataframe(result.importance, use_container_width=True)
                importance_fig = px.bar(result.importance.head(20).sort_values("importance_mean"), x="importance_mean", y="feature", orientation="h", error_x="importance_std", title="Permutation importance (top 20)")
                st.plotly_chart(importance_fig, use_container_width=True)

            if result.correlation_matrix.shape[0] > 1:
                st.markdown("#### Training-split Spearman correlation matrix")
                corr = result.correlation_matrix.loc[result.feature_names, result.feature_names]
                heatmap = px.imshow(corr, zmin=-1, zmax=1, color_continuous_scale="RdBu", aspect="auto", title="Spearman rho (training data only)")
                st.plotly_chart(heatmap, use_container_width=True)

            with st.expander("Detailed evaluation"):
                if task == "classification":
                    classes = metrics.get("classes", [])
                    cm = pd.DataFrame(metrics["confusion_matrix"], index=[f"Actual: {x}" for x in classes], columns=[f"Predicted: {x}" for x in classes])
                    st.dataframe(cm, use_container_width=True)
                    st.json(metrics["classification_report"])
                else:
                    predictions = pd.DataFrame({"actual": result.y_test.to_numpy(), "predicted": result.y_pred})
                    st.dataframe(predictions, use_container_width=True)

            model_buffer = io.BytesIO()
            joblib.dump(result.pipeline, model_buffer)
            st.download_button("Download fitted scikit-learn pipeline", model_buffer.getvalue(), "pyradgui_baseline_model.joblib", "application/octet-stream")
            summary_json = {
                "task": task,
                "target_column": target,
                "model": model_name,
                "scaler": scaler_name,
                "spearman_threshold": spearman_threshold,
                "selected_features": result.feature_names,
                "removed_features": result.dropped_features,
                "metrics": metrics,
                "note": "Single holdout evaluation; feature selection, imputation and scaling were fitted on the training split only.",
            }
            st.download_button("Download analysis summary (JSON)", json.dumps(summary_json, indent=2, default=str), "pyradgui_analysis_summary.json", "application/json")
        except Exception as exc:
            st.error(f"Analysis failed: {exc}")


def render_about_tab() -> None:
    st.subheader("About this modernization")
    st.markdown(
        """
        **PyRadGUI Web** is a modern, modular successor scaffold for the original Tkinter application.

        - **Extraction:** 3D NIfTI/NRRD/MHA image and segmentation inputs; ROI-name matching for segmentation folders; label-value selection; Original, LoG, and Wavelet image types; bin width, sigma, normalization, resampling settings; CSV export.
        - **DICOM batch:** per-patient CT + RTSTRUCT conversion through a separately installed Plastimatch executable.
        - **Analysis:** feature-table upload; Standard, Robust, Min-Max, or no scaling; configurable absolute Spearman threshold; classification/regression baselines; held-out metrics, selected-feature listing, permutation importance, and model/summary downloads.
        - **Leakage control:** split before learning the Spearman filter, imputer, scaler, and model. For scientific use, use nested cross-validation and/or an independent validation cohort as appropriate.

        This is an alpha implementation. Validate the converted masks, image geometry, parameters, extracted features, and model results on your own test studies before research or clinical use. The application is not a medical device and does not provide diagnostic recommendations.
        """
    )
    st.markdown("**Repository:** [Bionic-TMH/PyRadGUI](https://github.com/Bionic-TMH/PyRadGUI)")
    st.markdown("**External executable:** Plastimatch is not bundled; install it separately and verify `plastimatch --version`.")


extraction_tab, analysis_tab, about_tab = st.tabs(["1 · Extraction", "2 · Analysis", "About / compatibility"])
with extraction_tab:
    render_extraction_tab()
with analysis_tab:
    render_analysis_tab()
with about_tab:
    render_about_tab()
