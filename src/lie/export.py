"""Export the trained model for the Chrome extension.

Produces everything the extension needs to score posts entirely inside the
browser -- no Python server in the loop:

  model/encoder.onnx   the MiniLM transformer (raw hidden states; the JS side
                       does the mean pooling + L2 normalize)
  model/vocab.txt      WordPiece vocabulary for the JS tokenizer
  model/head.json      scaler stats, per-label logistic coefficients,
                       thresholds, display names, and tokenizer settings

One-time build step, like `lie label`: nothing at extension runtime calls
back into Python.
"""

from __future__ import annotations

import json
from pathlib import Path

from .features import STRUCTURAL_FEATURES
from .schema import KEEP_KEYS, LABELS
from .train import SlopModel


def export(model_path: Path, out_dir: Path) -> None:
    import torch

    from .features import get_encoder

    out_dir.mkdir(parents=True, exist_ok=True)
    model = SlopModel.load(model_path)
    st = get_encoder(model.encoder_name)
    tokenizer = st.tokenizer
    transformer = st[0].auto_model
    transformer.eval()

    # ---- encoder.onnx -------------------------------------------------
    # A thin wrapper pins down the exact signature the extension will call;
    # exporting BertModel directly trips over its kwarg-heavy forward().
    class Encoder(torch.nn.Module):
        def __init__(self, inner):
            super().__init__()
            self.inner = inner

        def forward(self, input_ids, attention_mask, token_type_ids):
            out = self.inner(
                input_ids=input_ids,
                attention_mask=attention_mask,
                token_type_ids=token_type_ids,
            )
            return out.last_hidden_state

    dummy = tokenizer(
        ["a post", "another slightly longer post"],
        return_tensors="pt", padding=True,
    )
    onnx_path = out_dir / "encoder.onnx"
    dyn = {0: "batch", 1: "seq"}
    torch.onnx.export(
        Encoder(transformer),
        (dummy["input_ids"], dummy["attention_mask"], dummy["token_type_ids"]),
        str(onnx_path),
        input_names=["input_ids", "attention_mask", "token_type_ids"],
        output_names=["last_hidden_state"],
        dynamic_axes={
            "input_ids": dyn, "attention_mask": dyn, "token_type_ids": dyn,
            "last_hidden_state": dyn,
        },
        opset_version=14,
        # The default dynamo exporter needs onnxscript and rewrites the graph;
        # the legacy tracer is fine for a plain BERT and keeps deps small.
        dynamo=False,
    )
    print(f"encoder.onnx  {onnx_path.stat().st_size / 1e6:.1f} MB")

    # ---- vocab.txt ----------------------------------------------------
    # Written by hand rather than via save_vocabulary(), whose filename
    # changes across transformers versions; the JS tokenizer wants one token
    # per line, line number = token id.
    vocab = sorted(tokenizer.get_vocab().items(), key=lambda kv: kv[1])
    vocab_path = out_dir / "vocab.txt"
    # newline="\n" matters: Windows newline translation would otherwise put
    # \r into every token the JS tokenizer looks up.
    vocab_path.write_text(
        "\n".join(t for t, _ in vocab), encoding="utf-8", newline="\n"
    )
    print(f"vocab.txt     {len(vocab)} tokens")

    # ---- head.json ----------------------------------------------------
    head = {
        "encoder": model.encoder_name,
        "max_len": int(st.max_seq_length),
        "do_lower_case": bool(getattr(tokenizer, "do_lower_case", True)),
        "structural_features": list(STRUCTURAL_FEATURES),
        "scaler_mean": [float(x) for x in model.scaler.mean_],
        "scaler_scale": [float(x) for x in model.scaler.scale_],
        "keep_keys": list(KEEP_KEYS),
        "pretty": {label.key: label.title.lower() for label in LABELS},
        "labels": {
            key: {
                "coef": [float(w) for w in clf.coef_[0]],
                "intercept": float(clf.intercept_[0]),
                # Keep-labels and disabled labels carry no usable threshold;
                # null means "can never fire".
                "threshold": (
                    t if (t := model.thresholds.get(key)) is not None and t <= 1.0
                    else None
                ),
            }
            for key, clf in model.classifiers.items()
        },
    }
    head_path = out_dir / "head.json"
    head_path.write_text(json.dumps(head), encoding="utf-8")
    print(f"head.json     {head_path.stat().st_size / 1e3:.0f} KB "
          f"({len(head['labels'])} labels)")

    # ---- parity check -------------------------------------------------
    # Run one text through the ONNX graph and compare against the
    # sentence-transformers embedding; a mismatch here means the export is
    # broken and the extension would mis-score everything.
    import numpy as np
    import onnxruntime as ort_rt

    text = "Passed my AWS exam this morning after three months of studying."
    sess = ort_rt.InferenceSession(str(onnx_path))
    enc = tokenizer([text], return_tensors="np", padding=True)
    hidden = sess.run(
        ["last_hidden_state"],
        {
            "input_ids": enc["input_ids"].astype(np.int64),
            "attention_mask": enc["attention_mask"].astype(np.int64),
            "token_type_ids": enc["token_type_ids"].astype(np.int64),
        },
    )[0]
    mask = enc["attention_mask"][0].astype(np.float32)[:, None]
    pooled = (hidden[0] * mask).sum(0) / mask.sum()
    pooled = pooled / np.linalg.norm(pooled)
    reference = st.encode([text], normalize_embeddings=True)[0]
    diff = float(np.abs(pooled - reference).max())
    print(f"parity        max |onnx - reference| = {diff:.2e}")
    if diff > 1e-4:
        raise SystemExit("ONNX export does not reproduce the encoder; aborting.")
