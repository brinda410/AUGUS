"""The dependency-free tree evaluator must match LightGBM exactly on the shipped model."""

from pathlib import Path

import numpy as np
import pytest

from app.analysis.trees import TreeModel

MODEL = Path(__file__).resolve().parents[1] / "models" / "pronunciation_lgbm.txt"
lgb = pytest.importorskip("lightgbm")


def test_matches_lightgbm_on_random_inputs():
    ours = TreeModel.load(MODEL)
    theirs = lgb.Booster(model_file=str(MODEL))
    rng = np.random.default_rng(0)
    rows = rng.uniform(-1, 12, size=(2000, ours.n_features))
    rows[::50, 3] = np.nan  # missing values follow LightGBM's rules too
    expected = theirs.predict(rows)
    got = np.array([ours.predict(list(r)) for r in rows])
    assert np.max(np.abs(got - expected)) < 1e-9


def test_rejects_wrong_feature_count():
    with pytest.raises(ValueError):
        TreeModel.load(MODEL).predict([0.0])
