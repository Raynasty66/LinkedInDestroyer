// The model runtime: this is where posts actually get judged. No server,
// no network -- nothing a post says ever leaves this machine.
//
// HOW A POST BECOMES A VERDICT:
//
//   1. content.js sends over a batch of post texts (see "messaging" at the
//      bottom of this file).
//   2. The text is cleaned and split into tokens the model understands
//      ("tokenizer" section -- a WordPiece tokenizer, same as BERT's).
//   3. Simple counts are taken -- length, emoji, hashtags, one-liner
//      ratio, etc. ("structural features" section).
//   4. The MiniLM encoder (model/encoder.onnx, running on onnxruntime-web)
//      turns the tokens into a 384-number embedding, and small logistic
//      heads (model/head.json) turn embedding + counts into per-label
//      scores ("scoring" section).
//   5. A label whose score clears its tuned threshold makes the post
//      slop; the verdict goes back to content.js, which plays the show.
//
// The tokenizer and feature code deliberately mirror src/lie/corpus.py and
// features.py -- the model must see posts here EXACTLY as it did during
// training, or its scores drift.

let bootError = null;
try {
  importScripts("ort/ort.min.js");
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = chrome.runtime.getURL("ort/");
} catch (e) {
  bootError = String(e && e.stack ? e.stack : e);
}

// ---------------------------------------------------------------- loading

let ready = null; // Promise<{head, vocab, session}>

function init() {
  if (!ready) {
    ready = (async () => {
      const [head, vocabText, modelBuf] = await Promise.all([
        fetch(chrome.runtime.getURL("model/head.json")).then((r) => r.json()),
        fetch(chrome.runtime.getURL("model/vocab.txt")).then((r) => r.text()),
        fetch(chrome.runtime.getURL("model/encoder.onnx")).then((r) =>
          r.arrayBuffer()
        ),
      ]);
      const vocab = new Map();
      // \r-tolerant: a vocab written on Windows must still tokenize.
      vocabText.split("\n").forEach((tok, i) =>
        vocab.set(tok.replace(/\r$/, ""), i)
      );
      const session = await ort.InferenceSession.create(modelBuf, {
        executionProviders: ["wasm"],
      });
      return { head, vocab, session };
    })();
    ready.catch(() => { ready = null; }); // allow retry after a failed load
  }
  return ready;
}

// ------------------------------------------------- tokenizer (BERT uncased)

const PUNCT = /\p{P}/u;
const MN = /\p{Mn}/gu;
const WS = /\s/u;

function isPunct(ch) {
  const c = ch.codePointAt(0);
  return (
    (c >= 33 && c <= 47) || (c >= 58 && c <= 64) ||
    (c >= 91 && c <= 96) || (c >= 123 && c <= 126) || PUNCT.test(ch)
  );
}

function isCJK(c) {
  return (
    (c >= 0x4e00 && c <= 0x9fff) || (c >= 0x3400 && c <= 0x4dbf) ||
    (c >= 0x20000 && c <= 0x2a6df) || (c >= 0x2a700 && c <= 0x2b73f) ||
    (c >= 0x2b740 && c <= 0x2b81f) || (c >= 0x2b820 && c <= 0x2ceaf) ||
    (c >= 0xf900 && c <= 0xfaff) || (c >= 0x2f800 && c <= 0x2fa1f)
  );
}

function basicTokenize(text) {
  // clean + space out CJK, mirroring transformers' BasicTokenizer
  let cleaned = "";
  for (const ch of text) {
    const c = ch.codePointAt(0);
    if (c === 0 || c === 0xfffd) continue;
    if (/[\p{Cc}\p{Cf}]/u.test(ch) && !/[\t\n\r]/.test(ch)) continue;
    if (WS.test(ch)) { cleaned += " "; continue; }
    cleaned += isCJK(c) ? ` ${ch} ` : ch;
  }
  const out = [];
  for (const word of cleaned.split(/\s+/)) {
    if (!word) continue;
    // lowercase + strip accents (uncased model)
    const lowered = word.toLowerCase().normalize("NFD").replace(MN, "");
    let cur = "";
    for (const ch of lowered) {
      if (isPunct(ch)) {
        if (cur) out.push(cur);
        out.push(ch);
        cur = "";
      } else {
        cur += ch;
      }
    }
    if (cur) out.push(cur);
  }
  return out;
}

function wordpiece(token, vocab) {
  const chars = Array.from(token);
  if (chars.length > 100) return [vocab.get("[UNK]")];
  const ids = [];
  let start = 0;
  while (start < chars.length) {
    let end = chars.length;
    let found = null;
    while (start < end) {
      const sub = (start > 0 ? "##" : "") + chars.slice(start, end).join("");
      if (vocab.has(sub)) { found = vocab.get(sub); break; }
      end -= 1;
    }
    if (found === null) return [vocab.get("[UNK]")];
    ids.push(found);
    start = end;
  }
  return ids;
}

function encodeText(text, vocab, maxLen) {
  let ids = [];
  for (const tok of basicTokenize(text)) ids.push(...wordpiece(tok, vocab));
  ids = ids.slice(0, maxLen - 2);
  return [vocab.get("[CLS]"), ...ids, vocab.get("[SEP]")];
}

// ------------------------------------- structural features (corpus.py twin)

const STYLED = [[0x1d400, 0x1d7ff], [0x1f150, 0x1f19a], [0x24b6, 0x24e9]];
const EMOJI = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{1F900}-\u{1F9FF}]/gu;
const LOG1P_KEYS = new Set([
  "emoji_count", "line_count", "em_dash_count",
  "hashtag_count", "char_count", "mean_line_len",
]);
const round = (x, p) => Math.round(x * 10 ** p) / 10 ** p;

function normalizeText(raw) {
  // corpus.normalize() minus ftfy -- DOM text has no mojibake to repair.
  let s = raw
    .replace(/[\u00A0\u2007\u202F]/g, " ")
    .replace(/[\u200B\u200C\u200D\uFEFF]/g, "");

  const isStyled = (c) => STYLED.some(([a, b]) => c >= a && c <= b);
  let styled = 0, letters = 0;
  for (const ch of s) {
    const st = isStyled(ch.codePointAt(0));
    if (st) styled += 1;
    if (st || /\p{L}/u.test(ch)) letters += 1;
  }

  let folded = "";
  for (const ch of s) {
    if (isStyled(ch.codePointAt(0))) {
      const d = ch.normalize("NFKC");
      folded += /^[\x00-\x7F]*$/.test(d) ? d : "";
    } else {
      folded += ch;
    }
  }
  folded = folded.trim();
  const nChars = Array.from(folded).length;
  if (nChars < 40) return null;

  const lines = folded.split(/\r\n|[\n\r\v\f\x1c\x1d\x1e\u0085\u2028\u2029]/)
    .map((l) => l.trim()).filter(Boolean);
  const lens = lines.length ? lines.map((l) => Array.from(l).length) : [0];
  const shortLines = lens.filter((n) => n < 60).length;

  return {
    text: folded,
    feats: {
      styled_char_ratio: round(letters ? styled / letters : 0, 4),
      emoji_count: (folded.match(EMOJI) || []).length,
      line_count: lines.length,
      mean_line_len: round(lens.reduce((a, b) => a + b, 0) / lens.length, 2),
      short_line_ratio: round(shortLines / lens.length, 4),
      em_dash_count: (folded.match(/—/g) || []).length,
      hashtag_count: (folded.match(/#/g) || []).length,
      char_count: nChars,
    },
  };
}

function structuralVector(feats, head) {
  return head.structural_features.map((key, i) => {
    let v = Number(feats[key] || 0);
    if (LOG1P_KEYS.has(key)) v = Math.log1p(Math.max(v, 0));
    return (v - head.scaler_mean[i]) / head.scaler_scale[i];
  });
}

// ---------------------------------------------------------------- scoring

function verdictFrom(x, head) {
  const fired = [];
  for (const [key, spec] of Object.entries(head.labels)) {
    let z = spec.intercept;
    for (let i = 0; i < spec.coef.length; i++) z += spec.coef[i] * x[i];
    const p = 1 / (1 + Math.exp(-z));
    if (spec.threshold !== null && p >= spec.threshold) fired.push([key, p]);
  }
  fired.sort((a, b) => b[1] - a[1]);
  return {
    slop: fired.length > 0,
    label: fired.length ? head.pretty[fired[0][0]] || fired[0][0] : "",
    score: fired.length ? fired[0][1] : 0.0,
  };
}

async function scoreBatch(items) {
  const { head, vocab, session } = await init();
  const results = {};
  const prepped = [];
  for (const item of items) {
    const n = normalizeText(item.text);
    if (!n) results[item.key] = { slop: false, label: "", score: 0.0 };
    else prepped.push({ key: item.key, ...n });
  }

  const CHUNK = 4; // keep peak wasm memory modest
  for (let at = 0; at < prepped.length; at += CHUNK) {
    const chunk = prepped.slice(at, at + CHUNK);
    const encs = chunk.map((p) => encodeText(p.text, vocab, head.max_len));
    const B = chunk.length;
    const L = Math.max(...encs.map((e) => e.length));
    const ids = new BigInt64Array(B * L);
    const mask = new BigInt64Array(B * L);
    const types = new BigInt64Array(B * L);
    encs.forEach((enc, b) => {
      enc.forEach((id, i) => {
        ids[b * L + i] = BigInt(id);
        mask[b * L + i] = 1n;
      });
    });
    const out = await session.run({
      input_ids: new ort.Tensor("int64", ids, [B, L]),
      attention_mask: new ort.Tensor("int64", mask, [B, L]),
      token_type_ids: new ort.Tensor("int64", types, [B, L]),
    });
    const hidden = out.last_hidden_state; // [B, L, H]
    const H = hidden.dims[2];
    chunk.forEach((p, b) => {
      const emb = new Float64Array(H);
      const n = encs[b].length;
      for (let i = 0; i < n; i++) {
        const base = (b * L + i) * H;
        for (let d = 0; d < H; d++) emb[d] += hidden.data[base + d];
      }
      let norm = 0;
      for (let d = 0; d < H; d++) { emb[d] /= n; norm += emb[d] * emb[d]; }
      norm = Math.sqrt(norm) || 1;
      const x = new Array(H);
      for (let d = 0; d < H; d++) x[d] = emb[d] / norm;
      x.push(...structuralVector(p.feats, head));
      results[p.key] = verdictFrom(x, head);
    });
  }
  return results;
}

// --------------------------------------------------------------- messaging

chrome.runtime.onMessage.addListener((msg, sender, respond) => {
  if (msg.type !== "score") return;
  scoreBatch(msg.items)
    .then((verdicts) => respond({ ok: true, verdicts }))
    .catch((e) => respond({ ok: false, error: String(e) }));
  return true; // keep the channel open for the async respond
});
