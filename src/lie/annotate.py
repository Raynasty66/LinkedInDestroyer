"""Hand-label posts to build a gold set.

The point of labeling by hand is not to produce training data -- 80 posts will
not train anything. It is to produce ground truth you can measure the automatic
labeler against. Claude labels all your posts; the gold set tells you whether
to believe it.

Keyboard-driven, because the only way anyone labels 80 posts is if each one
takes three seconds.
"""

from __future__ import annotations

import json
import random
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .schema import KEEP_KEYS, LABELS, NUKE_KEYS

_TITLES = {label.key: label.title for label in LABELS}

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Annotate</title>
<style>
  :root { --bg:#0f0d15; --panel:#191527; --line:#2c2542; --ink:#e8e4f0;
          --dim:#9a92b0; --purple:#a855f7; --good:#34d399; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink);
    font:15px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
    display:flex; justify-content:center; padding:32px 20px 80px; }
  main { width:100%; max-width:720px; }
  .bar { display:flex; justify-content:space-between; align-items:baseline;
    margin-bottom:18px; }
  h1 { font-size:16px; margin:0; font-weight:600; }
  .count { color:var(--dim); font-size:13px; font-variant-numeric:tabular-nums; }
  .post { background:var(--panel); border:1px solid var(--line); border-radius:10px;
    padding:18px; white-space:pre-wrap; max-height:44vh; overflow-y:auto;
    font-size:14px; line-height:1.65; }
  .grp { font-size:11px; letter-spacing:.09em; text-transform:uppercase;
    color:var(--dim); margin:22px 0 9px; }
  .keys { display:flex; flex-wrap:wrap; gap:9px; }
  .k { padding:10px 15px; border-radius:8px; border:1px solid var(--line);
    background:var(--panel); color:var(--ink); cursor:pointer; font-size:14px;
    display:flex; align-items:center; gap:9px; user-select:none; }
  .k:hover { border-color:var(--dim); }
  .k.on { border-color:var(--purple); background:#2a1f42; }
  .k.on.good { border-color:var(--good); background:#16332a; }
  .k kbd { background:#0c0a12; border:1px solid var(--line); border-radius:4px;
    padding:1px 7px; font:12px ui-monospace,monospace; color:var(--dim); }
  .actions { margin-top:26px; display:flex; gap:10px; align-items:center; }
  button.go { padding:11px 26px; border:0; border-radius:8px; background:var(--purple);
    color:#fff; font-size:15px; font-weight:600; cursor:pointer; }
  button.go:hover { background:#9333ea; }
  button.ghost { padding:11px 18px; border:1px solid var(--line); border-radius:8px;
    background:transparent; color:var(--dim); font-size:14px; cursor:pointer; }
  .hint { color:var(--dim); font-size:13px; margin-top:20px;
    border-top:1px solid var(--line); padding-top:14px; }
  .done { text-align:center; padding:60px 0; }
  .done h2 { color:var(--good); }
</style></head><body><main>
  <div class="bar"><h1>Gold set</h1><span class="count" id="count"></span></div>
  <div id="body"></div>
</main><script>
const KEEP = __KEEP__, NUKE = __NUKE__, TITLES = __TITLES__;
const ORDER = [...KEEP, ...NUKE];
let post = null, picked = new Set();

function render(){
  const b = document.getElementById('body');
  if(!post){ b.innerHTML = '<div class="done"><h2>Done</h2>'+
    '<p>Gold set saved. Close this tab.</p></div>';
    document.getElementById('count').textContent=''; return; }
  let h = '<div class="post">'+post.text.replace(/</g,'&lt;')+'</div>';
  h += '<div class="grp">Worth keeping</div><div class="keys">';
  KEEP.forEach((k,i)=>{ h += btn(k, i+1, true); });
  h += '</div><div class="grp">Slop</div><div class="keys">';
  NUKE.forEach((k,i)=>{ h += btn(k, KEEP.length+i+1, false); });
  h += '</div><div class="actions">'+
       '<button class="go" onclick="save()">Save &amp; next <kbd>\u21b5</kbd></button>'+
       '<button class="ghost" onclick="skip()">Skip <kbd>s</kbd></button>'+
       '</div><p class="hint">Pick every category that applies &mdash; a post can '+
       'be several. Pick none if it is ordinary and none of these fit.</p>';
  b.innerHTML = h;
}
function btn(k, num, good){
  const on = picked.has(k) ? ' on'+(good?' good':'') : '';
  return '<div class="k'+on+'" onclick="toggle(\\''+k+'\\')"><kbd>'+num+'</kbd>'+TITLES[k]+'</div>';
}
function toggle(k){ picked.has(k) ? picked.delete(k) : picked.add(k); render(); }

async function load(){
  const r = await fetch('/next'); const d = await r.json();
  post = d.post; picked = new Set();
  document.getElementById('count').textContent =
    d.done + ' labeled  \u00b7  ' + d.remaining + ' left';
  render();
}
async function save(){
  if(!post) return;
  await fetch('/save',{method:'POST',body:JSON.stringify(
    {id:post.id, labels:[...picked]})});
  load();
}
async function skip(){
  if(!post) return;
  await fetch('/skip',{method:'POST',body:JSON.stringify({id:post.id})});
  load();
}
document.addEventListener('keydown',e=>{
  if(e.key==='Enter'){ e.preventDefault(); save(); return; }
  if(e.key==='s'){ skip(); return; }
  const n = parseInt(e.key,10);
  if(n>=1 && n<=ORDER.length) toggle(ORDER[n-1]);
});
load();
</script></body></html>"""


def serve(
    posts_path: Path,
    gold_path: Path,
    port: int = 8001,
    limit: int = 80,
    seed: int = 0,
) -> None:
    rows = []
    with posts_path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))

    done: set[str] = set()
    if gold_path.exists():
        with gold_path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    done.add(json.loads(line)["id"])

    # Shuffle deterministically so the gold set is a fair sample of the feed
    # rather than whatever happened to be scrolled first.
    random.Random(seed).shuffle(rows)
    queue = [r for r in rows if r["id"] not in done][:limit]

    print(f"{len(done)} already labeled, {len(queue)} queued (limit {limit}).")
    if not queue:
        print("Nothing left to label. Raise --limit or collect more posts.")
        return

    gold_path.parent.mkdir(parents=True, exist_ok=True)
    state = {"i": 0}
    by_id = {r["id"]: r for r in rows}

    page = (
        PAGE.replace("__KEEP__", json.dumps(list(KEEP_KEYS)))
        .replace("__NUKE__", json.dumps(list(NUKE_KEYS)))
        .replace("__TITLES__", json.dumps(_TITLES))
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/next":
                i = state["i"]
                post = queue[i] if i < len(queue) else None
                return self._json({
                    "post": {"id": post["id"], "text": post["text"]} if post else None,
                    "done": len(done),
                    "remaining": max(0, len(queue) - i),
                })
            body = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length).decode("utf-8"))

            if self.path == "/save":
                chosen = set(data.get("labels", []))
                post = by_id[data["id"]]
                # Stored as hard 0/1 so it can be compared directly against
                # Claude's continuous scores thresholded at 0.5.
                row = {
                    "id": post["id"],
                    "text": post["text"],
                    "source": post.get("source", ""),
                    "labels": {k: (1.0 if k in chosen else 0.0) for k in _TITLES},
                    "annotator": "human",
                }
                with gold_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                done.add(post["id"])
                print(f"  {len(done)}  {sorted(chosen) or '(none)'}")

            state["i"] += 1
            self._json({"ok": True})

    url = f"http://localhost:{port}"
    print(f"\n  {url}\n\n  Keys 1-{len(_TITLES)} toggle, Enter saves, s skips.")
    print("  Ctrl+C here when you're done.\n")
    webbrowser.open(url)

    server = HTTPServer(("127.0.0.1", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\nStopped. {len(done)} labeled -> {gold_path}")
