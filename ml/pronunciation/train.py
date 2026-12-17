"""Train and evaluate the pronunciation scorer on speechocean762 features.

Target: the utterance-level expert *accuracy* score (0-10, average of five experts).
Split: the dataset's official train/test split, which is by speaker (125 + 125 speakers),
so test speakers are never seen in training.

Models compared on the test split:
  1. rule baseline     - the Milestone 1 clarity proxy (mean recognition confidence)
  2. ridge regression  - linear model on the same features
  3. LightGBM          - gradient-boosted trees, hyper-parameters chosen by speaker-grouped CV

Metrics: Pearson r, Spearman rho, MAE, and share of predictions within 1 point of the experts.
The chosen model is written to backend/models/ and its numbers to evals/results/pronunciation.json.

    python ml/pronunciation/train.py
"""

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.analysis.pronunciation import FEATURES, META_FILE, MODEL_FILE

CACHE = Path(os.environ.get("AUGUS_CACHE", Path.home() / ".cache" / "augus"))
MODEL_DIR = ROOT / "backend" / "models"
RESULTS = ROOT / "evals" / "results"
TARGET = "accuracy"
SEED = 13


def metrics(y: np.ndarray, p: np.ndarray) -> dict:
    return {
        "pearson_r": round(float(pearsonr(y, p)[0]), 3),
        "spearman_rho": round(float(spearmanr(y, p)[0]), 3),
        "mae": round(float(np.mean(np.abs(y - p))), 3),
        "within_1_point": round(float(np.mean(np.abs(y - p) <= 1.0)), 3),
    }


def rule_baseline(frame: pd.DataFrame) -> np.ndarray:
    """Milestone 1 proxy: mean confidence mapped linearly from [0.6, 0.96] onto [4, 9]."""
    return np.clip(4 + (frame["conf_mean"].to_numpy() - 0.6) / 0.36 * 5, 0, 10)


def main() -> None:
    import lightgbm as lgb

    train = pd.read_parquet(CACHE / "features_train.parquet")
    test = pd.read_parquet(CACHE / "features_test.parquet")
    X, y, groups = train[FEATURES].to_numpy(), train[TARGET].to_numpy(), train["speaker"].to_numpy()
    Xt, yt = test[FEATURES].to_numpy(), test[TARGET].to_numpy()
    print(f"train {len(train)} utterances / {train['speaker'].nunique()} speakers; test {len(test)} / {test['speaker'].nunique()}")

    # ------------------------------------------------ model selection by speaker-grouped CV
    grid = [
        {"num_leaves": nl, "learning_rate": lr, "min_child_samples": mcs}
        for nl in (7, 15, 31) for lr in (0.03, 0.06) for mcs in (10, 25)
    ]
    best, best_score, best_rounds = None, -1.0, 0
    cv = GroupKFold(n_splits=5)
    for params in grid:
        scores, rounds = [], []
        for tr, va in cv.split(X, y, groups):
            model = lgb.LGBMRegressor(
                n_estimators=2000, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                reg_lambda=1.0, random_state=SEED, verbose=-1, **params,
            )
            model.fit(X[tr], y[tr], eval_set=[(X[va], y[va])], callbacks=[lgb.early_stopping(100, verbose=False)])
            scores.append(pearsonr(y[va], model.predict(X[va]))[0])
            rounds.append(model.best_iteration_)
        if np.mean(scores) > best_score:
            best, best_score, best_rounds = params, float(np.mean(scores)), int(np.mean(rounds))
    print(f"best params {best}, CV pearson {best_score:.3f}, rounds {best_rounds}")

    final = lgb.LGBMRegressor(
        n_estimators=max(best_rounds, 50), subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        reg_lambda=1.0, random_state=SEED, verbose=-1, **best,
    )
    final.fit(X, y)

    ridge = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-2, 3, 20))).fit(X, y)

    results = {
        "target": f"speechocean762 utterance {TARGET} (0-10, five experts)",
        "split": "official speaker-disjoint train/test split, every 4th utterance",
        "n_train": len(train),
        "n_test": len(test),
        "speakers_train": int(train["speaker"].nunique()),
        "speakers_test": int(test["speaker"].nunique()),
        "cv_pearson_lightgbm": round(best_score, 3),
        "params": best,
        "test": {
            "rule_baseline_confidence": metrics(yt, rule_baseline(test)),
            "ridge_regression": metrics(yt, ridge.predict(Xt)),
            "lightgbm": metrics(yt, np.clip(final.predict(Xt), 0, 10)),
        },
        "feature_importance_gain": {
            name: round(float(v), 1)
            for name, v in sorted(zip(FEATURES, final.booster_.feature_importance("gain")), key=lambda kv: -kv[1])
        },
        # Validation of the delivery features against expert fluency and prosody scores
        "feature_correlations_test": {
            label: {f: round(float(pearsonr(test[f], test[label])[0]), 3) for f in ("artic_rate_wps", "pause_share", "pitch_variation_st", "conf_mean")}
            for label in ("fluency", "prosodic")
        },
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    print(json.dumps(results["test"], indent=1))

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    final.booster_.save_model(str(MODEL_DIR / MODEL_FILE))
    version = f"lgbm-so762-{datetime.now(UTC):%Y%m%d}"
    (MODEL_DIR / META_FILE).write_text(json.dumps({"version": version, "features": FEATURES, "target": TARGET, "test": results["test"]["lightgbm"]}, indent=1))
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "pronunciation.json").write_text(json.dumps({"model_version": version, **results}, indent=1))
    print(f"saved {MODEL_DIR / MODEL_FILE}")


if __name__ == "__main__":
    main()
