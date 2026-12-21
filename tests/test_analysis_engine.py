import numpy as np
import pandas as pd

from pyradgui_web.analysis_engine import spearman_prune


def test_spearman_prune_drops_highly_correlated_features():
    rng = np.random.default_rng(7)
    a = rng.normal(size=100)
    data = pd.DataFrame({"a": a, "b": a * 2 + rng.normal(scale=0.001, size=100), "c": rng.normal(size=100)})
    kept, dropped, corr = spearman_prune(data, threshold=0.90)
    assert "a" in kept
    assert "b" in dropped
    assert "c" in kept
    assert abs(corr.loc["a", "b"]) > 0.90


def test_spearman_prune_removes_all_missing_features():
    data = pd.DataFrame({"a": [1, 2, 3, 4], "empty": [np.nan] * 4})
    kept, dropped, corr = spearman_prune(data, threshold=0.90)
    assert kept == ["a"]
    assert dropped == []
    assert "empty" not in corr.columns
