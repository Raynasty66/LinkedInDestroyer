// Scores posts against the local model server (uv run lie paste --no-browser).
// Fetching happens here in the service worker: host_permissions covers
// 127.0.0.1, so the page's own CSP and CORS rules never get a say.

const SCORER = "http://127.0.0.1:8000/batch";

chrome.runtime.onMessage.addListener((msg, sender, respond) => {
  if (msg.type !== "score") return;
  fetch(SCORER, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(msg.items),
  })
    .then((r) => r.json())
    .then((verdicts) => respond({ ok: true, verdicts }))
    .catch((e) => respond({ ok: false, error: String(e) }));
  return true; // keep the channel open for the async respond
});
