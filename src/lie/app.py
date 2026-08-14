"""A local paste-a-post page. Nothing leaves your machine.

Uses the standard library's http.server rather than adding a web framework —
this is a single-user local tool, not a service, and one fewer dependency is
worth more here than the ergonomics of a real framework.
"""

from __future__ import annotations

import json
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>LinkedInDestroyer</title>
<style>
  :root {
    --bg:#0f0d15; --panel:#191527; --line:#2c2542; --ink:#e8e4f0;
    --dim:#9a92b0; --purple:#a855f7; --good:#34d399;
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink);
    font:15px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
    display:flex; justify-content:center; padding:40px 20px; }
  main { width:100%; max-width:680px; }
  h1 { font-size:20px; margin:0 0 4px; letter-spacing:-.01em; }
  p.sub { color:var(--dim); margin:0 0 24px; font-size:14px; }
  textarea { width:100%; min-height:220px; padding:14px; border-radius:10px;
    border:1px solid var(--line); background:var(--panel); color:var(--ink);
    font:14px/1.6 ui-monospace,"Cascadia Code",Menlo,monospace; resize:vertical; }
  textarea:focus { outline:none; border-color:var(--purple); }
  button { margin-top:12px; padding:11px 22px; border:0; border-radius:8px;
    background:var(--purple); color:#fff; font-size:15px; font-weight:600;
    cursor:pointer; }
  button:hover { background:#9333ea; }
  button:disabled { opacity:.5; cursor:default; }
  #out { margin-top:28px; }
  .verdict { font-size:19px; font-weight:700; margin-bottom:18px; }
  .nuke { color:var(--purple); }
  .clean { color:var(--good); }
  .row { margin-bottom:14px; }
  .row .top { display:flex; justify-content:space-between; font-size:13px;
    margin-bottom:5px; }
  .row .name { color:var(--dim); }
  .row .val { font-variant-numeric:tabular-nums; }
  .track { height:7px; background:#241e38; border-radius:4px; overflow:hidden; }
  .fill { height:100%; border-radius:4px; background:#4b4266; transition:width .3s; }
  .fill.hit { background:var(--purple); }
  .fill.good { background:var(--good); }
  .group { font-size:11px; letter-spacing:.09em; text-transform:uppercase;
    color:var(--dim); margin:20px 0 10px; }
  .group:first-of-type { margin-top:0; }
  .hint { color:var(--dim); font-size:13px; margin-top:22px;
    border-top:1px solid var(--line); padding-top:14px; }
  .err { color:#f87171; }
</style></head><body><main>
  <h1>LinkedInDestroyer</h1>
  <p class="sub">Paste a LinkedIn post. Scored locally &mdash; nothing is uploaded.</p>
  <textarea id="t" placeholder="Paste the post here..." autofocus></textarea>
  <button id="b" onclick="go()">Analyze</button>
  <div id="out"></div>
</main><script>
const NAMES = {
  milestone:"Genuine milestone", helpful_info:"Helpful information",
  commercial_pitch:"Commercial pitch", empty_content:"Says nothing",
  engagement_bait:"Engagement bait", fabricated_story:"Fabricated story"
};
const KEEP = ["milestone","helpful_info"];

function bar(k, v, flagged, good){
  return '<div class="row"><div class="top"><span class="name">'+NAMES[k]+
         '</span><span class="val">'+v.toFixed(2)+'</span></div>'+
         '<div class="track"><div class="fill'+(flagged?' hit':'')+
         (good?' good':'')+'" style="width:'+(v*100)+'%"></div></div></div>';
}

async function go(){
  const text = document.getElementById('t').value;
  const out = document.getElementById('out');
  const btn = document.getElementById('b');
  if(!text.trim()){ out.innerHTML=''; return; }
  btn.disabled = true; btn.textContent = 'Analyzing...';
  try {
    const r = await fetch('/score',{method:'POST',body:text});
    const d = await r.json();
    if(d.error){ out.innerHTML='<p class="err">'+d.error+'</p>'; return; }

    const entries = Object.entries(d.scores);
    const keep = entries.filter(([k])=>KEEP.includes(k));
    const nuke = entries.filter(([k])=>!KEEP.includes(k));

    let h;
    if(d.is_slop){
      const worst = nuke.sort((a,b)=>b[1]-a[1])[0];
      h = '<div class="verdict nuke">NUKED &mdash; '+NAMES[worst[0]]+' '+worst[1].toFixed(2)+'</div>';
    } else {
      const best = keep.sort((a,b)=>b[1]-a[1])[0];
      h = '<div class="verdict clean">Kept'+(best && best[1]>0.5
          ? ' &mdash; reads as '+NAMES[best[0]].toLowerCase() : '')+'</div>';
    }

    h += '<div class="group">Worth keeping</div>';
    for(const [k,v] of keep) h += bar(k, v, false, true);
    h += '<div class="group">Slop</div>';
    for(const [k,v] of nuke) h += bar(k, v, d.flagged[k], false);

    h += '<p class="hint">Green bars are reasons to keep a post; purple bars '+
         'crossed a nuke threshold. Scores are independent &mdash; a post can '+
         'be a real milestone <em>and</em> engagement bait at the same time.</p>';
    out.innerHTML = h;
  } catch(e){ out.innerHTML='<p class="err">'+e+'</p>'; }
  finally { btn.disabled=false; btn.textContent='Analyze'; }
}
document.getElementById('t').addEventListener('keydown',e=>{
  if((e.metaKey||e.ctrlKey)&&e.key==='Enter') go();
});
</script></body></html>"""


def serve(model_path: Path, port: int = 8000, open_browser: bool = True) -> None:
    from .predict import Classifier

    print("Loading model...")
    clf = Classifier(model_path)
    print("Ready.\n")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # keep the terminal quiet; this is a UI, not a service

        def do_GET(self):
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            text = self.rfile.read(length).decode("utf-8", errors="replace")

            verdict = clf.score(text)
            if verdict is None:
                payload = {"error": "Too short to score — paste a full post."}
            else:
                payload = {
                    "is_slop": verdict.is_slop,
                    "scores": verdict.scores,
                    "flagged": verdict.flagged,
                }

            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    url = f"http://localhost:{port}"
    print(f"  {url}\n\nPress Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(url)

    server = HTTPServer(("127.0.0.1", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
