// LinkedInDestroyer detection: find posts, check the kill list, condemn.
// The show lives in fx.js; this file only decides what dies.

// Newest-markup-first selectors; LinkedIn renames its classes constantly.
const POST_TEXT_SELECTORS = [
  "[data-testid='expandable-text-box']",
  "[data-view-name='feed-commentary']",
  "div.update-components-text",
  "span.break-words",
];
const POST_CARD_SELECTORS = [
  "[data-testid='mainFeed'] [role='listitem']",
  "[data-view-name='feed-full-update']",
  "div.feed-shared-update-v2",
  "div[data-urn*='activity']",
  "article",
];

// Any post mentioning one of these is destroyed on sight.
const KILL_WORDS = [
  { pattern: /\bA\.?I\.?\b/, label: "says AI" },
  { pattern: /y\s*combinator|\bYC\b/i, label: "Y Combinator" },
  { pattern: /claude/i, label: "Claude" },
  { pattern: /GPT/i, label: "GPT" },
  { pattern: /OpenAI/i, label: "OpenAI" },
  { pattern: /anthropic/i, label: "Anthropic" },
  { pattern: /\bLLMs?\b/, label: "LLM" },
  { pattern: /agentic/i, label: "agentic" },
  { pattern: /copilot/i, label: "Copilot" },
  { pattern: /gemini/i, label: "Gemini" },
];

// A post is keyed by its first 200 chars, stable across LinkedIn re-renders.
const killList = new Map(); // post key -> which kill word it matched

// Walks up from a post's text element to the whole post card around it.
function cardOf(postText) {
  // LinkedIn wraps each feed post in an element marked role="listitem".
  const feedItem = postText.closest("[role='listitem']");
  if (feedItem) return feedItem;
  // Older markup: try each known card wrapper, newest first.
  for (const selector of POST_CARD_SELECTORS) {
    const card = postText.closest(selector);
    if (card) return card;
  }
  return null; // could not tell which post this text belongs to
}

// Scan every post on screen and nuke any whose text hits a kill word.
function scan() {
  // Use the first selector that finds anything on this page.
  let postTexts = [];
  for (const selector of POST_TEXT_SELECTORS) {
    postTexts = [...document.querySelectorAll(selector)];
    if (postTexts.length) break;
  }
  for (const postText of postTexts) {
    if (postText.closest(".lie-burst")) continue; // exploding debris copies a post's text, never judge it
    const text = (postText.innerText || "").trim();
    if (!text) continue; // empty element, nothing to judge
    const key = text.slice(0, 200).toLowerCase(); // fingerprint that survives LinkedIn rebuilding the HTML
    const card = cardOf(postText);
    if (!card) continue; // no card found, nothing safe to nuke

    let label = killList.get(key); // did an earlier scan already judge this post?
    if (label === undefined) {
      // First sighting: test each kill word once, then cache the verdict.
      for (const rule of KILL_WORDS) {
        if (rule.pattern.test(text)) {
          label = rule.label;
          killList.set(key, label);
          break; // one match is enough
        }
      }
    }
    if (label !== undefined) {
      card.dataset.eliminateVerdict = label; // the reason, visible in DevTools
      Effects.nuke(card, key);
    }
  }
}

// Re-scan every 1.2 seconds, standing down while a show is playing.
function tick() {
  if (!chrome.runtime || !chrome.runtime.id) {
    clearInterval(timer); // the extension was reloaded out from under us
    return;
  }
  if (Effects.showing()) return;
  scan();
  document.documentElement.dataset.eliminatedCount = String(killList.size);
}

// Effects is null in iframes; the scanner runs in the top page only.
let timer = null;
if (Effects) {
  timer = setInterval(tick, 1200);
  tick();
}
