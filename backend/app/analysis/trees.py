"""Run a saved LightGBM regression model without importing LightGBM.

LightGBM saves models as plain-text decision trees. Importing the library at run time costs
about 125 MB of memory (it pulls in pandas and scikit-learn), more than the rest of the
analysis together, which matters on a 512 MB server. This module reads the text format and
evaluates the trees directly; `tests/test_trees.py` checks it matches LightGBM's own predictions.

Supported: numerical splits (the only kind the pronunciation model uses), any missing-value
handling, regression output. Categorical splits are rejected when the model is loaded.
"""

import math
from dataclasses import dataclass
from pathlib import Path

_DEFAULT_LEFT = 2  # decision_type bit 1
_MISSING_TYPE_SHIFT = 2  # decision_type bits 2-3: 0 none, 1 zero, 2 NaN
_ZERO_EPS = 1e-35  # LightGBM's kZeroThreshold


@dataclass(frozen=True)
class Tree:
    split_feature: tuple[int, ...]
    threshold: tuple[float, ...]
    decision_type: tuple[int, ...]
    left_child: tuple[int, ...]
    right_child: tuple[int, ...]
    leaf_value: tuple[float, ...]

    def predict(self, x: list[float]) -> float:
        if not self.split_feature:  # a single-leaf tree
            return self.leaf_value[0]
        node = 0
        while node >= 0:
            value = x[self.split_feature[node]]
            dt = self.decision_type[node]
            missing = (dt >> _MISSING_TYPE_SHIFT) & 3
            if math.isnan(value) and missing != 2:
                value = 0.0
            if (missing == 1 and abs(value) <= _ZERO_EPS) or (missing == 2 and math.isnan(value)):
                go_left = bool(dt & _DEFAULT_LEFT)
            else:
                go_left = value <= self.threshold[node]
            node = self.left_child[node] if go_left else self.right_child[node]
        return self.leaf_value[~node]


class TreeModel:
    def __init__(self, trees: list[Tree], n_features: int) -> None:
        self.trees = trees
        self.n_features = n_features

    @classmethod
    def load(cls, path: Path) -> "TreeModel":
        header: dict[str, str] = {}
        blocks: list[dict[str, str]] = []
        current = header
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("Tree="):
                current = {}
                blocks.append(current)
            elif line.startswith("end of trees"):
                break
            elif "=" in line:
                key, value = line.split("=", 1)
                current[key] = value
        if header.get("objective", "").split()[0] != "regression":
            raise ValueError(f"Only regression models are supported, not {header.get('objective')}")
        trees = []
        for b in blocks:
            if int(b.get("num_cat", "0")):
                raise ValueError("Categorical splits are not supported")

            def ints(key: str, b: dict[str, str] = b) -> tuple[int, ...]:
                return tuple(int(v) for v in b.get(key, "").split())

            def floats(key: str, b: dict[str, str] = b) -> tuple[float, ...]:
                return tuple(float(v) for v in b.get(key, "").split())

            trees.append(Tree(ints("split_feature"), floats("threshold"), ints("decision_type"),
                              ints("left_child"), ints("right_child"), floats("leaf_value")))
        return cls(trees, int(header["max_feature_idx"]) + 1)

    def predict(self, x: list[float]) -> float:
        if len(x) != self.n_features:
            raise ValueError(f"Expected {self.n_features} features, got {len(x)}")
        return sum(t.predict(x) for t in self.trees)
