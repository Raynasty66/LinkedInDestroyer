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
from .train import SlopModel

DEFAULT_MODEL_PATH = Path("models/slop.joblib")


@dataclass
class Verdict:
    text: str
    scores: dict[str, float]
    flagged: dict[str, bool]

    @property
    def is_slop(self) -> bool:
        return any(self.flagged.values())

    @property
    def worst(self) -> tuple[str, float]:
        """The label with the highest score — what to show on a tombstone."""
        return max(self.scores.items(), key=lambda pair: pair[1])

    def __str__(self) -> str:
        label, score = self.worst
        verdict = f"NUKE ({label} {score:.2f})" if self.is_slop else "clean"
        detail = "  ".join(
            f"{'*' if self.flagged[k] else ' '}{k}={v:.2f}"
            for k, v in self.scores.items()
        )
        return f"{verdict:<28} {detail}"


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
                flagged[key] = prob >= self.model.thresholds[key]
            verdicts.append(Verdict(text=post.text, scores=scores, flagged=flagged))
        return verdicts

    def score(self, text: str) -> Verdict | None:
        results = self.score_many([text])
        return results[0] if results else None
