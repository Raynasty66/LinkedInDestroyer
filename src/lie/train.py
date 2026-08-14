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
from .schema import DEFAULT_THRESHOLDS, LABEL_KEYS, NUKE_KEYS

POSITIVE_AT = 0.5

# A nuke label only fires above a threshold chosen so that, on out-of-fold
# predictions, at least PRECISION_TARGET of what it flags is slop of SOME
# kind (any nuke label >= 0.5). Precision is measured against any-slop, not
# the label's own name, because the nuke is per-post: flagging a pitch as
# bait wastes nothing, but flagging a milestone as anything eats a post the
# user wanted kept -- which is the one failure this project exists to avoid.
PRECISION_TARGET = 0.90
# If no threshold gets a label's any-slop precision even this high, the label
# may not fire on its own at all: its threshold is set above 1.0 (score still
# reported, autonomous nuking disabled) until more training data exists.
SAFETY_FLOOR = 0.75
THRESHOLD_FLOOR = 0.55
DISABLED = 1.01


def tune_threshold(y_any_slop: np.ndarray, cv_probs: np.ndarray) -> float:
    """Lowest threshold whose flags are PRECISION_TARGET any-slop-precise.

    Lower threshold = more recall, so among thresholds precise enough we take
    the smallest. If the target is out of reach, fall back to the MOST precise
    point available -- and if even that is below SAFETY_FLOOR, disable the
    label rather than ship a trigger that mostly eats honest posts.
    """
    fallback = (0.0, DISABLED)
    for t in np.arange(THRESHOLD_FLOOR, 0.96, 0.01):
        flagged = cv_probs >= t
        if flagged.sum() < 3:   # too few flags to trust a precision estimate
            break
        precision = float(y_any_slop[flagged].mean())
        if precision > fallback[0]:
            fallback = (precision, float(t))
        if precision >= PRECISION_TARGET:
            return round(float(t), 2)
    if fallback[0] >= SAFETY_FLOOR:
        return round(fallback[1], 2)
    return DISABLED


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
    from sklearn.model_selection import cross_val_predict, train_test_split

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
    thresholds = dict(DEFAULT_THRESHOLDS)
    cv_by_key: dict[str, np.ndarray] = {}

    # "Is this post slop of some kind" -- the truth the thresholds tune on.
    y_any_slop = np.array(
        [1 if any(row["labels"].get(k, 0.0) >= POSITIVE_AT for k in NUKE_KEYS)
         else 0 for row in rows]
    )

    print(f"\nTraining on {len(idx_train)}, evaluating on {len(idx_test)}\n")
    print(f"{'label':<18} {'pos':>6} {'AP':>7} {'AUC':>7} {'F1':>7} {'thr':>6}")
    print("-" * 56)

    def make_clf():
        # class_weight balanced matters here: 'fake_story' is genuinely rare,
        # and an unweighted fit would learn to always predict 0 and score well.
        return LogisticRegression(
            max_iter=2000, C=1.0, class_weight="balanced", random_state=seed
        )

    for key in LABEL_KEYS:
        y = np.array(
            [1 if row["labels"].get(key, 0.0) >= POSITIVE_AT else 0 for row in rows]
        )
        y_train, y_test = y[idx_train], y[idx_test]

        n_pos = int(y_train.sum())
        if n_pos < 10 or n_pos == len(y_train):
            print(f"{key:<18} {n_pos:>6}   -- too few positives, skipped --")
            continue

        # Held-out metrics from a split fit...
        clf = make_clf()
        clf.fit(X[idx_train], y_train)
        probs = clf.predict_proba(X[idx_test])[:, 1]

        # ...then a nuke threshold tuned on out-of-fold probabilities over the
        # whole set (never on the same fit that produced them), and a final
        # classifier refit on everything -- with only a few hundred rows, the
        # 20% held out for metrics is too much signal to leave on the table.
        if key in NUKE_KEYS:
            cv_probs = cross_val_predict(
                make_clf(), X, y, cv=5, method="predict_proba"
            )[:, 1]
            cv_by_key[key] = cv_probs
            thresholds[key] = tune_threshold(y_any_slop, cv_probs)

        preds = (probs >= thresholds.get(key, 0.5)).astype(int)
        final = make_clf()
        final.fit(X, y)
        classifiers[key] = final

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
            f"{row_metrics['f1_at_default_threshold']:>7.3f} "
            f"{thresholds.get(key, 0.5):>6.2f}"
        )

    if not classifiers:
        raise SystemExit("No label had enough positives to train on.")

    # The number that actually matters: out-of-fold behavior of the per-post
    # verdict (any nuke label over its threshold) at the tuned thresholds.
    if cv_by_key:
        flagged_any = np.zeros(len(rows), dtype=bool)
        for key, cv_probs in cv_by_key.items():
            flagged_any |= cv_probs >= thresholds[key]
        y_keep_only = np.array(
            [1 if (any(row["labels"].get(k, 0.0) >= POSITIVE_AT for k in
                       ("milestone", "helpful_info")) and not y_any_slop[i])
             else 0 for i, row in enumerate(rows)]
        )
        n_flag = int(flagged_any.sum())
        eaten = int((flagged_any & (y_keep_only == 1)).sum())
        precision = float(y_any_slop[flagged_any].mean()) if n_flag else float("nan")
        recall = float(flagged_any[y_any_slop == 1].mean())
        print(
            f"\nverdict (out-of-fold): nukes {n_flag}/{len(rows)} posts, "
            f"{precision:.0%} of them slop; catches {recall:.0%} of all slop; "
            f"eats {eaten} keep-only post(s)"
        )
        disabled = [k for k in cv_by_key if thresholds[k] > 1.0]
        if disabled:
            print(
                f"disabled (can't fire without eating honest posts at this "
                f"data size): {', '.join(disabled)}"
            )

    model = SlopModel(
        encoder_name=ENCODER_NAME,
        scaler=scaler,
        classifiers=classifiers,
        thresholds=thresholds,
        metrics=metrics,
        n_train=len(rows),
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
