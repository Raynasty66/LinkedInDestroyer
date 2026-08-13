"""Feature construction: sentence embedding + structural signal.

The embedding carries meaning ("this reads like a fabricated anecdote"); the
structural features carry shape ("this is 14 lines averaging 31 characters,
which is broetry"). Neither alone is enough — a MiniLM embedding of broetry
looks much like an embedding of the same sentences run together, because the
line breaks mostly vanish in the tokenizer.

The encoder is loaded lazily and cached, because importing sentence_transformers
costs a few seconds and `lie` has subcommands that never need it.
"""

from __future__ import annotations

import numpy as np

ENCODER_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# Order is load-bearing: it must match between training and inference, so it
# is defined once here and read from the saved model at predict time.
STRUCTURAL_FEATURES = (
    "styled_char_ratio",
    "emoji_count",
    "line_count",
    "mean_line_len",
    "short_line_ratio",
    "em_dash_count",
    "hashtag_count",
    "char_count",
)

_encoder = None


def get_encoder(name: str = ENCODER_NAME):
    global _encoder
    if _encoder is None:
        from sentence_transformers import SentenceTransformer

        _encoder = SentenceTransformer(name)
    return _encoder


def embed(texts: list[str], name: str = ENCODER_NAME, batch_size: int = 64):
    """Encode texts to normalized vectors. Normalizing makes the linear model's
    coefficients comparable across dimensions."""
    return get_encoder(name).encode(
        texts,
        batch_size=batch_size,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=len(texts) > 200,
    )


def structural_matrix(feature_dicts: list[dict]) -> np.ndarray:
    """Stack the structural features in canonical order.

    Counts are log1p-compressed: the difference between 0 and 3 emoji matters
    far more than the difference between 40 and 43, and a raw count would let
    one absurd post dominate the scaler.
    """
    rows = []
    for feats in feature_dicts:
        row = []
        for key in STRUCTURAL_FEATURES:
            value = float(feats.get(key, 0.0))
            if key in ("emoji_count", "line_count", "em_dash_count",
                       "hashtag_count", "char_count", "mean_line_len"):
                value = np.log1p(max(value, 0.0))
            row.append(value)
        rows.append(row)
    return np.asarray(rows, dtype=np.float32)


def build(texts: list[str], feature_dicts: list[dict], scaler=None,
          name: str = ENCODER_NAME):
    """Full feature matrix. Returns (X, scaler).

    Pass scaler=None at training time to fit a fresh one; pass the saved scaler
    at inference so the structural columns land on the same scale the
    coefficients were learned against.
    """
    from sklearn.preprocessing import StandardScaler

    embeddings = embed(texts, name=name)
    structural = structural_matrix(feature_dicts)

    if scaler is None:
        scaler = StandardScaler().fit(structural)
    structural = scaler.transform(structural)

    return np.hstack([embeddings, structural]).astype(np.float32), scaler
