"""Train the multi-label slop classifier.

One independent logistic regression per label — not a softmax over four classes,
because the labels genuinely co-occur and forcing them to compete would make the
model unable to say "this is both self-promotional and fabricated."

Continuous 0-1 scores from the labeler are binarized at 0.5 for fitting, but the
model outputs calibrated probabilities, so the thresholds stay tunable after the
fact without retraining.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .features import ENCODER_NAME, STRUCTURAL_FEATURES, build
from .schema import DEFAULT_THRESHOLDS, LABEL_KEYS

POSITIVE_AT = 0.5


@dataclass
class SlopModel:
    """Everything needed to score a post, in one picklable object."""

    encoder_name: str
    scaler: object
    classifiers: dict[str, object]
    thresholds: dict[str, float]
    structural_features: tuple[str, ...] = STRUCTURAL_FEATURES
    metrics: dict = field(default_factory=dict)
    n_train: int = 0

    def save(self, path: Path) -> None:
        import joblib

        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> "SlopModel":
        import joblib

        return joblib.load(path)


def load_labels(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def train(
    labels_path: Path,
    model_path: Path,
    test_size: float = 0.2,
    seed: int = 0,
) -> SlopModel:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
    from sklearn.model_selection import train_test_split

    rows = load_labels(labels_path)
    if len(rows) < 100:
        raise SystemExit(
            f"Only {len(rows)} labeled rows in {labels_path}. "
            "Need at least a few hundred for the split to mean anything — "
            "run `lie label` over more of the corpus first."
        )

    texts = [row["text"] for row in rows]
    feature_dicts = [row.get("features", {}) for row in rows]

    print(f"Encoding {len(texts)} posts...")
    X, scaler = build(texts, feature_dicts)

    idx_train, idx_test = train_test_split(
        np.arange(len(rows)), test_size=test_size, random_state=seed
    )

    classifiers: dict[str, object] = {}
    metrics: dict[str, dict] = {}

    print(f"\nTraining on {len(idx_train)}, evaluating on {len(idx_test)}\n")
    print(f"{'label':<18} {'pos':>6} {'AP':>7} {'AUC':>7} {'F1':>7}")
    print("-" * 50)

    for key in LABEL_KEYS:
        y = np.array(
            [1 if row["labels"].get(key, 0.0) >= POSITIVE_AT else 0 for row in rows]
        )
        y_train, y_test = y[idx_train], y[idx_test]

        n_pos = int(y_train.sum())
        if n_pos < 10 or n_pos == len(y_train):
            print(f"{key:<18} {n_pos:>6}   -- too few positives, skipped --")
            continue

        # class_weight balanced matters here: 'fake_story' is genuinely rare,
        # and an unweighted fit would learn to always predict 0 and score well.
        clf = LogisticRegression(
            max_iter=2000, C=1.0, class_weight="balanced", random_state=seed
        )
        clf.fit(X[idx_train], y_train)
        classifiers[key] = clf

        probs = clf.predict_proba(X[idx_test])[:, 1]
        # Keep-labels have no nuke threshold; score them at 0.5 for reporting.
        preds = (probs >= DEFAULT_THRESHOLDS.get(key, 0.5)).astype(int)

        row_metrics = {
            "n_positive_train": n_pos,
            "average_precision": float(average_precision_score(y_test, probs))
            if y_test.sum()
            else float("nan"),
            "roc_auc": float(roc_auc_score(y_test, probs))
            if 0 < y_test.sum() < len(y_test)
            else float("nan"),
            "f1_at_default_threshold": float(f1_score(y_test, preds, zero_division=0)),
        }
        metrics[key] = row_metrics

        print(
            f"{key:<18} {n_pos:>6} "
            f"{row_metrics['average_precision']:>7.3f} "
            f"{row_metrics['roc_auc']:>7.3f} "
            f"{row_metrics['f1_at_default_threshold']:>7.3f}"
        )

    if not classifiers:
        raise SystemExit("No label had enough positives to train on.")

    model = SlopModel(
        encoder_name=ENCODER_NAME,
        scaler=scaler,
        classifiers=classifiers,
        thresholds=dict(DEFAULT_THRESHOLDS),
        metrics=metrics,
        n_train=len(idx_train),
    )
    model.save(model_path)
    print(f"\nSaved -> {model_path}")
    return model


def top_features(model: SlopModel, label: str, n: int = 15) -> list[tuple[str, float]]:
    """Inspect what the structural half of the model keys on.

    Only the structural columns are nameable — the 384 embedding dimensions have
    no human-readable identity, so they're reported as an aggregate weight.
    """
    clf = model.classifiers.get(label)
    if clf is None:
        return []

    coefs = clf.coef_[0]
    n_struct = len(model.structural_features)
    embedding_norm = float(np.linalg.norm(coefs[:-n_struct]))

    named = [
        (name, float(weight))
        for name, weight in zip(model.structural_features, coefs[-n_struct:])
    ]
    named.sort(key=lambda pair: abs(pair[1]), reverse=True)
    return [("<embedding L2>", embedding_norm), *named][:n]
