"""A local paste-a-post page. Nothing leaves your machine.

Uses the standard library's http.server rather than adding a web framework —
this is a single-user local tool, not a service, and one fewer dependency is
worth more here than the ergonomics of a real framework.

The page is deliberately plain — default-ish fonts, white background, grey
bars. The one production is the Hollow Purple itself: on a slop verdict the
pasted post dims, the orbs converge (or the Gojo clip plays, served at /clip
when demo/assets has it), the beam lances through, and a hole is blown
straight through the middle of the post. The post is not collapsed or hidden;
it stays there, pierced.
"""

from __future__ import annotations

import json
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .fx import HOLE_URI
from .schema import LABELS

# Pretty per-axis names for the /batch endpoint the Chrome extension calls.
PRETTY = {label.key: label.title.lower() for label in LABELS}

CLIP_PATHS = (
    Path("demo/assets/gojo-channel-key.mp4"),
    Path("demo/assets/gojo-channel.mp4"),
)

_PAGE_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"><title>LinkedInDestroyer</title>
<style>
  body { font-family:system-ui,sans-serif; color:#111; background:#fff;
    max-width:680px; margin:40px auto; padding:0 16px; line-height:1.5; }
  h1 { font-size:20px; margin:0 0 2px; }
  p.sub { color:#777; font-size:14px; margin:0 0 20px; }
  textarea { width:100%; min-height:200px; padding:10px; font:14px/1.6 monospace;
    border:1px solid #999; box-sizing:border-box; }
  button { margin-top:10px; padding:8px 18px; font-size:15px; }
  #out { margin-top:24px; }
  .verdict { font-size:17px; margin:0 0 14px; }
  .err { color:#b00; }

  .post { border:1px solid #999; padding:14px; position:relative;
    background:#fff; }
  .post .body { font-size:14px; white-space:pre-wrap; word-wrap:break-word;
    max-height:340px; overflow:hidden; }
  .note { font-size:12px; color:#888; margin:6px 0 0; }
  .note a { color:#888; cursor:pointer; text-decoration:underline; }

  .row { margin:10px 0; font-size:13px; }
  .row .top { display:flex; justify-content:space-between; margin-bottom:3px; }
  .track { height:8px; background:#eee; position:relative; }
  .fill { height:100%; background:#bbb; }
  .fill.hit { background:#333; }
  .tick { position:absolute; top:-3px; bottom:-3px; width:2px; background:#666; }
  .group { font-size:11px; letter-spacing:.08em; text-transform:uppercase;
    color:#999; margin:18px 0 6px; }
  .hint { color:#888; font-size:12.5px; margin-top:20px; border-top:1px solid #ddd;
    padding-top:12px; }

  /* ---- the Hollow Purple (the one non-basic thing on this page) ---- */
  /* overflow:hidden keeps the clip's black frame from spilling past short
     posts -- inside the card it sits on the near-black dim, so it reads as
     composited even where the screen blend is isolated by the z-index. */
  .fx { position:absolute; inset:0; pointer-events:none; overflow:hidden;
    background:rgba(8,4,16,.82); animation:dim 1.35s ease forwards; }
  .fx.hasvideo { animation-duration:3s; }
  @keyframes dim { 0%{opacity:0} 10%{opacity:1} 84%{opacity:1} 100%{opacity:0} }
  .orb { position:absolute; top:50%; left:50%; width:32px; height:32px;
    margin:-16px 0 0 -16px; border-radius:50%; opacity:0; }
  .orb.blue { background:radial-gradient(circle at 35% 35%,#fff,#38bdf8 42%,#0b4a7a 100%);
    box-shadow:0 0 24px 10px rgba(56,189,248,.75);
    animation:inL .52s cubic-bezier(.45,0,.85,.45) forwards; }
  .orb.red { background:radial-gradient(circle at 35% 35%,#fff,#ff2d3d 42%,#6d0713 100%);
    box-shadow:0 0 24px 10px rgba(255,45,61,.7);
    animation:inR .52s cubic-bezier(.45,0,.85,.45) forwards; }
  @keyframes inL { 0%{opacity:0;transform:translateX(-300px) scale(.35)}
    20%{opacity:1} 100%{opacity:1;transform:translateX(-15px) scale(1.2)} }
  @keyframes inR { 0%{opacity:0;transform:translateX(300px) scale(.35)}
    20%{opacity:1} 100%{opacity:1;transform:translateX(15px) scale(1.2)} }
  .flash { position:absolute; left:50%; top:50%; width:10px; height:10px;
    margin:-5px 0 0 -5px; border-radius:50%; background:#fff; opacity:0;
    animation:flash .3s .5s ease-out forwards; }
  @keyframes flash { 0%{opacity:0;transform:scale(.4)}
    35%{opacity:1;transform:scale(7)} 100%{opacity:0;transform:scale(15)} }
  /* The shot: a violet sphere fired into the post. */
  .ball { position:absolute; left:50%; top:50%; width:96px; height:96px;
    border-radius:50%; opacity:0; pointer-events:none;
    background:radial-gradient(circle at 40% 40%, #fff, #d8b4fe 30%,
      #a855f7 60%, #6d28d9 100%);
    box-shadow:0 0 60px 30px rgba(168,85,247,.9),
               0 0 150px 75px rgba(124,58,237,.5);
    animation:shot .5s .58s ease-in forwards; }
  @keyframes shot {
    0%{opacity:0;transform:translate(-50%,-50%) scale(.2)}
    25%{opacity:1;transform:translate(-50%,-50%) scale(.9)}
    70%{opacity:1;transform:translate(-50%,-50%) scale(2.6)}
    100%{opacity:0;transform:translate(-50%,-50%) scale(3.4)} }
  .channel { position:absolute; left:50%; top:50%; width:340px; height:340px;
    margin:-170px 0 0 -170px; object-fit:contain; opacity:0; pointer-events:none;
    mix-blend-mode:screen; animation:chan .72s ease-out forwards; }
  @keyframes chan { 0%{opacity:0;transform:scale(.7)}
    18%{opacity:1;transform:scale(1)} 62%{opacity:1;transform:scale(1.06)}
    100%{opacity:0;transform:scale(1.15)} }
  .fx.hasvideo .orb { display:none; }
  .fx.hasvideo .channel { animation:chanv 2.38s linear forwards; }
  @keyframes chanv { 0%{opacity:0;transform:scale(.82)}
    7%{opacity:1;transform:scale(1)} 88%{opacity:1;transform:scale(1.05)}
    100%{opacity:0;transform:scale(1.14)} }
  .fx.hasvideo .flash { animation-delay:2.06s; }
  .fx.hasvideo .ball  { animation-delay:2.16s; }

  /* The aftermath: a hole through the post, not a collapsed post. */
  .hole { position:absolute; left:50%; top:50%; pointer-events:none;
    background:url("__HOLE__") center/contain no-repeat;
    animation:holein .28s cubic-bezier(.2,.8,.3,1.25) forwards; }
  @keyframes holein {
    0%{opacity:0;transform:translate(-50%,-50%) scale(.25) rotate(-18deg)}
    100%{opacity:1;transform:translate(-50%,-50%) scale(1) rotate(0)} }
</style></head><body>
  <h1>LinkedInDestroyer</h1>
  <p class="sub">Paste a LinkedIn post. Scored locally &mdash; slop gets a hole
  through it.</p>
  <textarea id="t" placeholder="Paste the post here..." autofocus></textarea>
  <br><button id="b" onclick="go()">Analyze</button>
  <div id="out"></div>
<script>
const NAMES = {
  milestone:"Genuine milestone", helpful_info:"Helpful information",
  commercial_pitch:"Commercial pitch", empty_content:"Says nothing",
  engagement_bait:"Engagement bait", fabricated_story:"Fabricated story"
};
const KEEP = ["milestone","helpful_info"];
const FX_HTML =
  '<video class="channel" muted playsinline preload="auto">' +
  '<source src="/clip" type="video/mp4"></video>' +
  '<div class="orb blue"></div><div class="orb red"></div>' +
  '<div class="flash"></div><div class="ball"></div>';

/* Probe once: does the server have the Gojo clip? 404 -> CSS orbs. */
let hasVideo = false;
(function(){
  const v = document.createElement('video');
  v.muted = true; v.preload = 'auto'; v.src = '/clip';
  v.addEventListener('loadeddata', () => { hasVideo = true; }, {once:true});
  v.load();
})();

/* Invalidates pending timers from an earlier analysis so a re-run can't
   pierce the new card with the old verdict's timers. */
let runToken = 0;

function bar(k, v, flagged, threshold){
  const tick = (threshold != null && threshold <= 1)
    ? '<div class="tick" style="left:'+(threshold*100)+'%" title="fires at '+
      threshold.toFixed(2)+'"></div>'
    : '';
  const name = flagged ? '<b>'+NAMES[k]+' (fired)</b>' : NAMES[k];
  return '<div class="row"><div class="top"><span>'+name+
         '</span><span>'+v.toFixed(2)+'</span></div>'+
         '<div class="track"><div class="fill'+(flagged?' hit':'')+
         '" style="width:'+(v*100)+'%"></div>'+tick+'</div></div>';
}

function fire(){
  const my = ++runToken;
  const post = document.getElementById('post');
  const fx = document.getElementById('fx');
  fx.innerHTML = FX_HTML;
  if(hasVideo){
    fx.classList.add('hasvideo');
    const v = fx.querySelector('video');
    if(v){ try { v.currentTime = 0; v.play(); } catch(e) {} }
  }
  fx.style.display = 'block';
  const holeAt = hasVideo ? 2510 : 950;
  const doneAt = hasVideo ? 3150 : 1550;
  setTimeout(() => {
    if(my !== runToken) return;
    const h = document.createElement('div');
    h.className = 'hole'; h.id = 'hole';
    // Big on purpose: the hole should blot out the post, not decorate it.
    const size = Math.min(post.offsetWidth * 0.95,
                          Math.max(340, post.offsetHeight * 1.2));
    h.style.width = h.style.height = size + 'px';
    post.appendChild(h);
  }, holeAt);
  setTimeout(() => {
    if(my !== runToken) return;
    fx.style.display = 'none'; fx.innerHTML = '';
    document.getElementById('note').style.display = '';
  }, doneAt);
}

function showAnyway(){
  runToken++;
  const h = document.getElementById('hole');
  if(h) h.remove();
  document.getElementById('note').style.display = 'none';
  const fx = document.getElementById('fx');
  fx.style.display = 'none'; fx.innerHTML = '';
}

async function go(){
  const text = document.getElementById('t').value;
  const out = document.getElementById('out');
  const btn = document.getElementById('b');
  runToken++;
  if(!text.trim()){ out.innerHTML = ''; return; }
  btn.disabled = true; btn.textContent = 'Analyzing...';
  try {
    const r = await fetch('/score', {method:'POST', body:text});
    const d = await r.json();
    if(d.error){ out.innerHTML = '<p class="err">'+d.error+'</p>'; return; }

    const entries = Object.entries(d.scores);
    const keep = entries.filter(([k]) => KEEP.includes(k));
    const nuke = entries.filter(([k]) => !KEEP.includes(k));
    // Name the axis that actually FIRED, never just the biggest number.
    const fired = nuke.filter(([k]) => d.flagged[k]).sort((a,b) => b[1]-a[1]);
    const worst = fired.length ? fired[0] : nuke.sort((a,b) => b[1]-a[1])[0];
    const best  = keep.sort((a,b) => b[1]-a[1])[0];

    let h;
    if(d.is_slop){
      h = '<p class="verdict"><b>NUKED &mdash; '+NAMES[worst[0]]+' '+
          worst[1].toFixed(2)+'</b></p>';
    } else {
      h = '<p class="verdict">Kept'+(best && best[1] > 0.5
          ? ' &mdash; reads as '+NAMES[best[0]].toLowerCase() : '')+'</p>';
    }

    h += '<div class="post" id="post"><div class="body"></div>'+
         '<div class="fx" id="fx" style="display:none"></div></div>'+
         '<p class="note" id="note" style="display:none">hollow purple &mdash; '+
         '<span></span> &middot; <a onclick="showAnyway()">show anyway</a></p>';

    h += '<div class="group">Worth keeping</div>';
    for(const [k,v] of keep) h += bar(k, v, false, null);
    h += '<div class="group">Slop</div>';
    for(const [k,v] of nuke)
      h += bar(k, v, d.flagged[k], (d.thresholds || {})[k]);
    h += '<p class="hint">Each slop bar has a tick at its firing point '+
         '&mdash; an axis nukes the post only when it passes its own tick, '+
         'so a 0.78 can fire while a 0.85 on a stricter axis does not. '+
         'Scores are independent.</p>';
    out.innerHTML = h;

    /* The post text goes in via textContent, never innerHTML. */
    out.querySelector('#post .body').textContent = text.trim();
    if(d.is_slop){
      out.querySelector('#note span').textContent =
        NAMES[worst[0]].toLowerCase()+' '+worst[1].toFixed(2);
      setTimeout(fire, 300);
    }
  } catch(e){ out.innerHTML = '<p class="err">'+e+'</p>'; }
  finally { btn.disabled = false; btn.textContent = 'Analyze'; }
}
document.getElementById('t').addEventListener('keydown', e => {
  if((e.metaKey || e.ctrlKey) && e.key === 'Enter') go();
});
</script></body></html>"""

PAGE = _PAGE_TEMPLATE.replace("__HOLE__", HOLE_URI)


def serve(model_path: Path, port: int = 8000, open_browser: bool = True) -> None:
    from .predict import Classifier

    print("Loading model...")
    clf = Classifier(model_path)
    print("Ready.\n")

    clip = next((p for p in CLIP_PATHS if p.exists()), None)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # keep the terminal quiet; this is a UI, not a service

        def do_GET(self):
            if self.path == "/clip":
                if clip is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                data = clip.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            # The Chrome extension's service worker calls this server from a
            # chrome-extension:// origin; localhost-only binding is still the
            # actual security boundary here.
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            text = self.rfile.read(length).decode("utf-8", errors="replace")

            if self.path == "/batch":
                # [{key, text}, ...] -> {key: {slop, label, score}} with the
                # label being the axis that actually FIRED, ready for the
                # extension to render.
                try:
                    items = json.loads(text)
                except json.JSONDecodeError:
                    self._json({"error": "bad json"})
                    return
                out = {}
                texts = [item.get("text", "") for item in items]
                verdicts = clf.score_many(texts) if texts else []
                for item, verdict in zip(items, verdicts):
                    if verdict is None:
                        out[item["key"]] = {"slop": False, "label": "", "score": 0.0}
                        continue
                    fired = sorted(
                        ((k, s) for k, s in verdict.scores.items()
                         if verdict.flagged.get(k)),
                        key=lambda kv: -kv[1],
                    )
                    out[item["key"]] = {
                        "slop": verdict.is_slop,
                        "label": PRETTY.get(fired[0][0], fired[0][0]) if fired else "",
                        "score": fired[0][1] if fired else 0.0,
                    }
                self._json(out)
                return

            verdict = clf.score(text)
            if verdict is None:
                payload = {"error": "Too short to score — paste a full post."}
            else:
                payload = {
                    "is_slop": verdict.is_slop,
                    "scores": verdict.scores,
                    "flagged": verdict.flagged,
                    "thresholds": clf.model.thresholds,
                }
            self._json(payload)

    url = f"http://localhost:{port}"
    print(f"  {url}\n\nPress Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(url)

    server = HTTPServer(("127.0.0.1", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
