"""Inference. This is the runtime — it never touches the network.

Loads the trained model off disk, encodes locally, and returns scores. No API
key is read, no request is made. `lie label` produced the training data once;
from here the classifier is self-contained.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .corpus import normalize
from .features import build
from .schema import KEEP_KEYS, NUKE_KEYS
from .train import SlopModel

DEFAULT_MODEL_PATH = Path("models/slop.joblib")


@dataclass
class Verdict:
    text: str
    scores: dict[str, float]
    flagged: dict[str, bool]

    @property
    def is_slop(self) -> bool:
        """Only the nuke labels can condemn a post.

        A high `milestone` score must never flag anything — the keep labels
        exist to give an honest post somewhere correct to live, not to trip
        the filter.
        """
        return any(self.flagged.get(key, False) for key in NUKE_KEYS)

    @property
    def worst(self) -> tuple[str, float]:
        """Highest-scoring nuke label — the reason to show on a tombstone."""
        nuke = {k: v for k, v in self.scores.items() if k in NUKE_KEYS}
        return max(nuke.items(), key=lambda pair: pair[1]) if nuke else ("", 0.0)

    @property
    def best(self) -> tuple[str, float]:
        """Highest-scoring keep label — why a post survived."""
        keep = {k: v for k, v in self.scores.items() if k in KEEP_KEYS}
        return max(keep.items(), key=lambda pair: pair[1]) if keep else ("", 0.0)

    def __str__(self) -> str:
        if self.is_slop:
            label, score = self.worst
            headline = f"NUKE ({label} {score:.2f})"
        else:
            label, score = self.best
            headline = f"keep ({label} {score:.2f})" if score else "keep"

        detail = "  ".join(
            f"{'*' if self.flagged.get(k) and k in NUKE_KEYS else ' '}{k}={v:.2f}"
            for k, v in self.scores.items()
        )
        return f"{headline:<28} {detail}"


class Classifier:
    """Wraps a trained SlopModel. Construct once, call score() many times."""

    def __init__(self, model_path: Path = DEFAULT_MODEL_PATH):
        if not Path(model_path).exists():
            raise SystemExit(
                f"No model at {model_path}. Build one with:\n"
                f"  lie corpus && lie label && lie train"
            )
        self.model = SlopModel.load(Path(model_path))

    def score_many(self, texts: list[str]) -> list[Verdict]:
        posts = []
        kept = []
        for i, text in enumerate(texts):
            post = normalize(text, f"input:{i}", "input")
            if post is not None:
                posts.append(post)
                kept.append(i)

        if not posts:
            return []

        X, _ = build(
            [p.text for p in posts],
            [p.to_dict() for p in posts],
            scaler=self.model.scaler,
            name=self.model.encoder_name,
        )

        verdicts = []
        for row, post in enumerate(posts):
            scores, flagged = {}, {}
            for key, clf in self.model.classifiers.items():
                prob = float(clf.predict_proba(X[row : row + 1])[0, 1])
                scores[key] = round(prob, 4)
                # Keep-labels have no threshold, so 1.1 makes them unflaggable.
                flagged[key] = prob >= self.model.thresholds.get(key, 1.1)
            verdicts.append(Verdict(text=post.text, scores=scores, flagged=flagged))
        return verdicts

    def score(self, text: str) -> Verdict | None:
        results = self.score_many([text])
        return results[0] if results else None
