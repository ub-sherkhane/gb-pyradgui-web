"""Leakage-aware feature processing and baseline machine-learning utilities."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, LinearRegression, Ridge
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, classification_report,
    confusion_matrix, f1_score, mean_absolute_error, mean_squared_error,
    precision_score, recall_score, r2_score, roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler, RobustScaler, StandardScaler
from sklearn.svm import SVC


SCALERS = {
    "None": None,
    "StandardScaler": StandardScaler,
    "MinMaxScaler": MinMaxScaler,
    "RobustScaler": RobustScaler,
}

CLASSIFIERS = {
    "Logistic regression": LogisticRegression(max_iter=2000, class_weight="balanced"),
    "Random forest": RandomForestClassifier(n_estimators=300, class_weight="balanced", random_state=42),
    "Support vector machine (RBF)": SVC(kernel="rbf", probability=True, class_weight="balanced", random_state=42),
}
REGRESSORS = {
    "Linear regression": LinearRegression(),
    "Ridge regression": Ridge(alpha=1.0),
    "Random forest regressor": RandomForestRegressor(n_estimators=300, random_state=42),
}


@dataclass
class AnalysisResult:
    pipeline: Pipeline
    metrics: dict[str, Any]
    y_test: pd.Series
    y_pred: np.ndarray
    y_prob: np.ndarray | None
    feature_names: list[str]
    dropped_features: list[str]
    correlation_matrix: pd.DataFrame
    importance: pd.DataFrame
    task: str
    target_column: str


def spearman_prune(
    X_train: pd.DataFrame,
    threshold: float = 0.90,
) -> tuple[list[str], list[str], pd.DataFrame]:
    """Remove redundant features based only on training data.

    Features are considered redundant when absolute Spearman rho is strictly greater
    than the selected threshold. To keep this deterministic and auditable, the function
    scans columns in their supplied order and keeps the first eligible feature.
    """
    if not 0.0 < float(threshold) <= 1.0:
        raise ValueError("Spearman threshold must be in (0, 1].")
    numeric = X_train.select_dtypes(include=[np.number]).copy()
    numeric = numeric.loc[:, ~numeric.isna().all(axis=0)]
    corr = numeric.corr(method="spearman").replace([np.inf, -np.inf], np.nan).fillna(0.0)
    columns = list(numeric.columns)
    kept: list[str] = []
    dropped: list[str] = []
    for col in columns:
        too_correlated = False
        for selected in kept:
            value = corr.loc[col, selected] if col in corr.index and selected in corr.columns else 0.0
            if abs(float(value)) > threshold:
                too_correlated = True
                break
        (dropped if too_correlated else kept).append(col)
    return kept, dropped, corr


def _safe_split(X: pd.DataFrame, y: pd.Series, test_size: float, seed: int, task: str):
    stratify = None
    if task == "classification":
        counts = y.value_counts(dropna=False)
        # Only stratify where each class can appear in both splits.
        n_test = int(np.ceil(len(y) * test_size))
        n_train = len(y) - n_test
        if len(counts) > 1 and int(counts.min()) >= 2 and n_test >= len(counts) and n_train >= len(counts):
            stratify = y
    return train_test_split(X, y, test_size=test_size, random_state=seed, stratify=stratify)


def train_baseline_model(
    data: pd.DataFrame,
    feature_columns: list[str],
    target_column: str,
    task: str = "classification",
    model_name: str = "Logistic regression",
    scaler_name: str = "StandardScaler",
    spearman_threshold: float = 0.90,
    test_size: float = 0.20,
    random_state: int = 42,
) -> AnalysisResult:
    """Split data first, then learn feature filtering, imputation, scaling and model on train only."""
    if target_column not in data.columns:
        raise ValueError(f"Target column '{target_column}' is not in the data.")
    features = [c for c in feature_columns if c in data.columns and c != target_column]
    if not features:
        raise ValueError("Select at least one feature column.")
    if not 0.1 <= float(test_size) <= 0.5:
        raise ValueError("Test-set fraction must be between 0.10 and 0.50.")
    if scaler_name not in SCALERS:
        raise ValueError(f"Unknown scaler: {scaler_name}")
    if task not in {"classification", "regression"}:
        raise ValueError("Task must be 'classification' or 'regression'.")

    working = data[features + [target_column]].copy()
    for col in features:
        working[col] = pd.to_numeric(working[col], errors="coerce")
    working[target_column] = working[target_column].replace(r"^\s*$", np.nan, regex=True)
    working = working.dropna(subset=[target_column])
    working = working.loc[:, [*features, target_column]]
    # Keep the candidate list intact until after the train/test split; all-missing
    # columns are then removed by spearman_prune using training data only.
    X = working[features]
    y = working[target_column]
    if task == "classification":
        if y.nunique() < 2:
            raise ValueError("Classification requires at least two target classes.")
        if int(y.value_counts().min()) < 2:
            raise ValueError("Each classification class needs at least two observations for a train/test evaluation.")
        if y.nunique() > 20:
            raise ValueError("Target has more than 20 unique values; confirm that it is categorical, or choose regression.")
        model_options = CLASSIFIERS
    else:
        y = pd.to_numeric(y, errors="coerce")
        valid = y.notna()
        X, y = X.loc[valid], y.loc[valid]
        if len(y) < 8:
            raise ValueError("At least 8 complete target observations are recommended for regression.")
        model_options = REGRESSORS
    if model_name not in model_options:
        raise ValueError(f"Model '{model_name}' is not available for task '{task}'.")
    if len(X) < 10:
        raise ValueError("At least 10 usable observations are recommended for a train/test evaluation.")

    X_train, X_test, y_train, y_test = _safe_split(X, y, float(test_size), int(random_state), task)
    kept, dropped, corr = spearman_prune(X_train, threshold=float(spearman_threshold))
    if not kept:
        raise ValueError("Spearman filtering removed all selected features. Increase the threshold.")
    X_train = X_train[kept]
    X_test = X_test[kept]

    steps: list[tuple[str, Any]] = [("imputer", SimpleImputer(strategy="median"))]
    scaler_class = SCALERS[scaler_name]
    if scaler_class is not None:
        steps.append(("scaler", scaler_class()))
    steps.append(("model", clone(model_options[model_name])))
    pipeline = Pipeline(steps)
    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)

    metrics: dict[str, Any]
    y_prob: np.ndarray | None = None
    if task == "classification":
        metrics = {
            "n_samples": int(len(working)),
            "n_train": int(len(X_train)),
            "n_test": int(len(X_test)),
            "n_classes": int(y.nunique()),
            "accuracy": float(accuracy_score(y_test, y_pred)),
            "balanced_accuracy": float(balanced_accuracy_score(y_test, y_pred)),
            "precision_weighted": float(precision_score(y_test, y_pred, average="weighted", zero_division=0)),
            "recall_weighted": float(recall_score(y_test, y_pred, average="weighted", zero_division=0)),
            "f1_weighted": float(f1_score(y_test, y_pred, average="weighted", zero_division=0)),
            "confusion_matrix": confusion_matrix(y_test, y_pred, labels=pipeline.named_steps["model"].classes_).tolist(),
            "classes": [str(v) for v in pipeline.named_steps["model"].classes_],
            "classification_report": classification_report(y_test, y_pred, output_dict=True, zero_division=0),
        }
        model = pipeline.named_steps["model"]
        if hasattr(model, "predict_proba"):
            y_prob = model.predict_proba(pipeline[:-1].transform(X_test))
            if y.nunique() == 2:
                try:
                    metrics["roc_auc"] = float(roc_auc_score(y_test, y_prob[:, 1]))
                except ValueError:
                    pass
    else:
        rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
        metrics = {
            "n_samples": int(len(working)),
            "n_train": int(len(X_train)),
            "n_test": int(len(X_test)),
            "mae": float(mean_absolute_error(y_test, y_pred)),
            "rmse": rmse,
            "r2": float(r2_score(y_test, y_pred)) if len(y_test) > 1 else float("nan"),
        }

    # Permutation importance is calculated on the held-out test split, after fit.
    try:
        perm = permutation_importance(pipeline, X_test, y_test, n_repeats=5, random_state=random_state, n_jobs=1)
        importance = pd.DataFrame({
            "feature": kept,
            "importance_mean": perm.importances_mean,
            "importance_std": perm.importances_std,
        }).sort_values("importance_mean", ascending=False).reset_index(drop=True)
    except Exception:
        importance = pd.DataFrame({"feature": kept, "importance_mean": np.nan, "importance_std": np.nan})

    return AnalysisResult(
        pipeline=pipeline,
        metrics=metrics,
        y_test=y_test,
        y_pred=np.asarray(y_pred),
        y_prob=y_prob,
        feature_names=kept,
        dropped_features=dropped,
        correlation_matrix=corr,
        importance=importance,
        task=task,
        target_column=target_column,
    )
