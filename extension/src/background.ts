// The model runtime: this is where posts actually get judged. No server,
// no network -- nothing a post says ever leaves this machine.
//
// HOW A POST BECOMES A VERDICT:
//
//   1. content.ts sends over a batch of post texts (see "messaging" at the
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
//      slop; the verdict goes back to content.ts, which plays the show.
//
// The tokenizer and feature code deliberately mirror src/lie/corpus.py and
// features.py -- the model must see posts here EXACTLY as it did during
// training, or its scores drift.

// ------------------------------------------------------ the shapes of data

// model/head.json, written by training: everything the classifier needs
// that is not the neural encoder itself.
interface HeadFile {
  max_len: number;                    // token budget per post, [CLS]/[SEP] included
  structural_features: StructuralKey[]; // count columns, in training order
  scaler_mean: number[];              // per-column mean seen in training...
  scaler_scale: number[];             // ...and spread, for standardizing
  labels: Record<string, LabelHead>;  // one logistic head per slop label
  pretty: Record<string, string>;     // label id -> human-readable name
}

// One logistic-regression head: probability = sigmoid(intercept + coef . x).
// A null threshold means the label is informational and never fires.
interface LabelHead {
  intercept: number;
  coef: number[];
  threshold: number | null;
}

// The raw counts taken from one post's text.
interface StructuralFeatures {
  styled_char_ratio: number;  // 𝐛𝐨𝐥𝐝-unicode letters / all letters
  emoji_count: number;
  line_count: number;
  mean_line_len: number;
  short_line_ratio: number;   // lines under 60 chars / all lines
  em_dash_count: number;
  hashtag_count: number;
  char_count: number;
}
type StructuralKey = keyof StructuralFeatures;

// What content.ts sends per post, and what it gets back.
interface ScoreItem { key: string; text: string; }
interface Verdict { slop: boolean; label: string; score: number; }

// Everything loaded once and reused for every batch.
interface Model {
  head: HeadFile;
  vocab: Map<string, number>;
  session: ort.InferenceSession;
}

// Kept for inspection in the service-worker console if the runtime fails
// to boot; scoring then reports the failure per batch.
let bootError: string | null = null;
try {
  importScripts("ort/ort.min.js");
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = chrome.runtime.getURL("ort/");
} catch (e) {
  bootError = String(e instanceof Error && e.stack ? e.stack : e);
}

// ---------------------------------------------------------------- loading

let ready: Promise<Model> | null = null;

function init(): Promise<Model> {
  if (!ready) {
    ready = (async () => {
      const [head, vocabText, modelBuf] = await Promise.all([
        fetch(chrome.runtime.getURL("model/head.json"))
          .then((r) => r.json() as Promise<HeadFile>),
        fetch(chrome.runtime.getURL("model/vocab.txt")).then((r) => r.text()),
        fetch(chrome.runtime.getURL("model/encoder.onnx")).then((r) =>
          r.arrayBuffer()
        ),
      ]);
      const vocab = new Map<string, number>();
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

function isPunct(ch: string): boolean {
  const c = ch.codePointAt(0)!;
  return (
    (c >= 33 && c <= 47) || (c >= 58 && c <= 64) ||
    (c >= 91 && c <= 96) || (c >= 123 && c <= 126) || PUNCT.test(ch)
  );
}

function isCJK(c: number): boolean {
  return (
    (c >= 0x4e00 && c <= 0x9fff) || (c >= 0x3400 && c <= 0x4dbf) ||
    (c >= 0x20000 && c <= 0x2a6df) || (c >= 0x2a700 && c <= 0x2b73f) ||
    (c >= 0x2b740 && c <= 0x2b81f) || (c >= 0x2b820 && c <= 0x2ceaf) ||
    (c >= 0xf900 && c <= 0xfaff) || (c >= 0x2f800 && c <= 0x2fa1f)
  );
}

function basicTokenize(text: string): string[] {
  // clean + space out CJK, mirroring transformers' BasicTokenizer
  let cleaned = "";
  for (const ch of text) {
    const c = ch.codePointAt(0)!;
    if (c === 0 || c === 0xfffd) continue;
    if (/[\p{Cc}\p{Cf}]/u.test(ch) && !/[\t\n\r]/.test(ch)) continue;
    if (WS.test(ch)) { cleaned += " "; continue; }
    cleaned += isCJK(c) ? ` ${ch} ` : ch;
  }
  const out: string[] = [];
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

// Splits one word into the vocabulary pieces the model knows: "unhappily"
// might become "un" + "##happ" + "##ily" (## marks a continuation). If no
// combination of pieces covers the word, it becomes the [UNK] token.
function wordpiece(token: string, vocab: Map<string, number>): number[] {
  const chars = Array.from(token);
  if (chars.length > 100) return [vocab.get("[UNK]")!];
  const ids: number[] = [];
  let start = 0;
  while (start < chars.length) {
    let end = chars.length;
    let found: number | null = null;
    while (start < end) {
      const sub = (start > 0 ? "##" : "") + chars.slice(start, end).join("");
      const id = vocab.get(sub);
      if (id !== undefined) { found = id; break; }
      end -= 1;
    }
    if (found === null) return [vocab.get("[UNK]")!];
    ids.push(found);
    start = end;
  }
  return ids;
}

// Full text -> token id list, capped at the model's max length and
// wrapped in the [CLS] ... [SEP] markers BERT-style models expect.
function encodeText(
  text: string, vocab: Map<string, number>, maxLen: number
): number[] {
  let ids: number[] = [];
  for (const tok of basicTokenize(text)) ids.push(...wordpiece(tok, vocab));
  ids = ids.slice(0, maxLen - 2);
  return [vocab.get("[CLS]")!, ...ids, vocab.get("[SEP]")!];
}

// ------------------------------------- structural features (corpus.py twin)

const STYLED = [[0x1d400, 0x1d7ff], [0x1f150, 0x1f19a], [0x24b6, 0x24e9]];
const EMOJI = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{1F900}-\u{1F9FF}]/gu;
const LOG1P_KEYS = new Set<StructuralKey>([
  "emoji_count", "line_count", "em_dash_count",
  "hashtag_count", "char_count", "mean_line_len",
]);
const round = (x: number, p: number) => Math.round(x * 10 ** p) / 10 ** p;

function normalizeText(
  raw: string
): { text: string; feats: StructuralFeatures } | null {
  // corpus.normalize() minus ftfy -- DOM text has no mojibake to repair.
  let s = raw
    .replace(/[\u00A0\u2007\u202F]/g, " ")
    .replace(/[\u200B\u200C\u200D\uFEFF]/g, "");

  const isStyled = (c: number) => STYLED.some(([a, b]) => c >= a && c <= b);
  let styled = 0, letters = 0;
  for (const ch of s) {
    const st = isStyled(ch.codePointAt(0)!);
    if (st) styled += 1;
    if (st || /\p{L}/u.test(ch)) letters += 1;
  }

  let folded = "";
  for (const ch of s) {
    if (isStyled(ch.codePointAt(0)!)) {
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

// Turns the raw counts into the exact numbers training used: counts get
// log-compressed (so 300 hashtags is not 300x worse than 1), then
// standardized against the training data's mean and spread.
function structuralVector(feats: StructuralFeatures, head: HeadFile): number[] {
  return head.structural_features.map((key, i) => {
    let value = Number(feats[key] || 0);
    if (LOG1P_KEYS.has(key)) value = Math.log1p(Math.max(value, 0));
    return (value - head.scaler_mean[i]) / head.scaler_scale[i];
  });
}

// ---------------------------------------------------------------- scoring

// The last step: numbers in, verdict out. For each of the six labels, a
// simple logistic-regression head (weights in head.json) turns the
// feature vector into a probability; a label whose probability clears
// its tuned threshold "fires". Highest-scoring fired label wins.
function verdictFrom(featureVector: number[], head: HeadFile): Verdict {
  const fired: Array<[string, number]> = [];
  for (const [labelName, weights] of Object.entries(head.labels)) {
    let logit = weights.intercept;
    for (let i = 0; i < weights.coef.length; i++) {
      logit += weights.coef[i] * featureVector[i];
    }
    const probability = 1 / (1 + Math.exp(-logit));
    if (weights.threshold !== null && probability >= weights.threshold) {
      fired.push([labelName, probability]);
    }
  }
  fired.sort((a, b) => b[1] - a[1]);
  return {
    slop: fired.length > 0,
    label: fired.length ? head.pretty[fired[0][0]] || fired[0][0] : "",
    score: fired.length ? fired[0][1] : 0.0,
  };
}

// The encoder returns one vector PER TOKEN; average one post's real tokens
// into a single vector (mean pooling), then scale it to unit length
// (L2 normalize) -- exactly what training did.
function pooledEmbedding(
  hidden: ort.Tensor, row: number, rowLength: number, tokenCount: number
): number[] {
  const width = hidden.dims[2];   // 384 numbers per token
  const pooled = new Float64Array(width);
  for (let i = 0; i < tokenCount; i++) {
    const base = (row * rowLength + i) * width;
    for (let d = 0; d < width; d++) pooled[d] += hidden.data[base + d];
  }
  let norm = 0;
  for (let d = 0; d < width; d++) {
    pooled[d] /= tokenCount;
    norm += pooled[d] * pooled[d];
  }
  norm = Math.sqrt(norm) || 1;
  const embedding = new Array<number>(width);
  for (let d = 0; d < width; d++) embedding[d] = pooled[d] / norm;
  return embedding;
}

// Scores a batch of posts: clean the text, tokenize it, run the neural
// encoder, pool its output into one 384-number "meaning vector" per
// post, append the structural counts, and let the heads decide.
async function scoreBatch(items: ScoreItem[]): Promise<Record<string, Verdict>> {
  const { head, vocab, session } = await init();
  const results: Record<string, Verdict> = {};

  const prepped: Array<{ key: string; text: string; feats: StructuralFeatures }> = [];
  for (const item of items) {
    const normalized = normalizeText(item.text);
    if (!normalized) {
      // Too short after cleanup -- not judged.
      results[item.key] = { slop: false, label: "", score: 0.0 };
    } else {
      prepped.push({ key: item.key, ...normalized });
    }
  }

  const CHUNK = 4; // posts per encoder run; keeps peak wasm memory modest
  for (let offset = 0; offset < prepped.length; offset += CHUNK) {
    const batch = prepped.slice(offset, offset + CHUNK);
    const tokenLists = batch.map((post) =>
      encodeText(post.text, vocab, head.max_len));

    // Pack the token ids into the rectangular tensors the encoder wants:
    // every row padded to the longest post in the batch, with the
    // attention mask marking which slots are real tokens.
    const batchSize = batch.length;
    const rowLength = Math.max(...tokenLists.map((t) => t.length));
    const ids = new BigInt64Array(batchSize * rowLength);
    const mask = new BigInt64Array(batchSize * rowLength);
    const types = new BigInt64Array(batchSize * rowLength);
    tokenLists.forEach((tokens, row) => {
      tokens.forEach((id, i) => {
        ids[row * rowLength + i] = BigInt(id);
        mask[row * rowLength + i] = 1n;
      });
    });

    const output = await session.run({
      input_ids: new ort.Tensor("int64", ids, [batchSize, rowLength]),
      attention_mask: new ort.Tensor("int64", mask, [batchSize, rowLength]),
      token_type_ids: new ort.Tensor("int64", types, [batchSize, rowLength]),
    });

    const hidden = output.last_hidden_state;
    batch.forEach((post, row) => {
      const featureVector =
        pooledEmbedding(hidden, row, rowLength, tokenLists[row].length);
      featureVector.push(...structuralVector(post.feats, head));
      results[post.key] = verdictFrom(featureVector, head);
    });
  }
  return results;
}

// --------------------------------------------------------------- messaging

interface ScoreRequest { type: "score"; items: ScoreItem[]; }

chrome.runtime.onMessage.addListener(
  (msg: ScoreRequest, _sender, respond) => {
    if (msg.type !== "score") return;
    scoreBatch(msg.items)
      .then((verdicts) => respond({ ok: true, verdicts }))
      .catch((e) => respond({
        ok: false,
        error: String(e) + (bootError ? " (boot: " + bootError + ")" : ""),
      }));
    return true; // keep the channel open for the async respond
  }
);
