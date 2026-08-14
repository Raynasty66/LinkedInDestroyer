"""A local paste-a-post page. Nothing leaves your machine.

Uses the standard library's http.server rather than adding a web framework —
this is a single-user local tool, not a service, and one fewer dependency is
worth more here than the ergonomics of a real framework.

A slop verdict doesn't just print a number: the pasted post is rendered as a
card and the Hollow Purple fires on it automatically. If the keyed Gojo clip
exists under demo/assets/ it is served at /clip and drives the channel beat;
otherwise the CSS orbs play, so the page works from a bare clone too.
"""

from __future__ import annotations

import json
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

CLIP_PATHS = (
    Path("demo/assets/gojo-channel-key.mp4"),
    Path("demo/assets/gojo-channel.mp4"),
)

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
  .track { height:7px; background:#241e38; border-radius:4px;
    position:relative; }
  .fill { height:100%; border-radius:4px; background:#514c63; transition:width .3s; }
  .fill.hit { background:var(--purple); }
  .fill.good { background:var(--good); }
  /* Where this axis starts firing. Right of the tick = nuked. */
  .tick { position:absolute; top:-3px; bottom:-3px; width:2px;
    background:#7d7395; border-radius:1px; }
  .group { font-size:11px; letter-spacing:.09em; text-transform:uppercase;
    color:var(--dim); margin:20px 0 10px; }
  .hint { color:var(--dim); font-size:13px; margin-top:22px;
    border-top:1px solid var(--line); padding-top:14px; }
  .err { color:#f87171; }

  /* ---- the pasted post, rendered as a card so there is something to nuke */
  .stage { position:relative; margin-bottom:18px; }
  .post { background:var(--panel); border:1px solid var(--line);
    border-radius:12px; padding:16px 18px; position:relative; overflow:hidden; }
  .post.kept { border-color:#1d4436; }
  .post .body { font-size:14px; white-space:pre-wrap; word-wrap:break-word;
    max-height:340px; overflow:hidden; }
  .post.dissolving { filter:url(#shred); animation:shredfall .78s ease-in forwards; }
  @keyframes shredfall {
    0%   { opacity:1;  transform:translateX(0)    scaleY(1);   }
    55%  { opacity:.55; transform:translateX(9px)  scaleY(.99); }
    100% { opacity:0;  transform:translateX(46px) scaleY(.93); }
  }
  .stage.collapsing { animation:collapse .42s .62s ease-in forwards; }
  @keyframes collapse { to { max-height:46px; margin-bottom:0; } }

  /* ---- effect layer ----
     No z-index, deliberately: a z-index would make .fx a stacking context,
     which isolates the video's mix-blend-mode and paints its black frame as
     an opaque box. DOM order already stacks .fx above the post. */
  .fx { position:absolute; inset:0; pointer-events:none; overflow:visible;
    display:none; }
  .fx.on { display:block; }
  .orb { position:absolute; top:50%; left:50%; width:34px; height:34px;
    margin:-17px 0 0 -17px; border-radius:50%; opacity:0; }
  .orb.blue {
    background:radial-gradient(circle at 35% 35%,#fff,#38bdf8 42%,#0b4a7a 100%);
    box-shadow:0 0 26px 10px rgba(56,189,248,.75);
    animation:inL .52s cubic-bezier(.45,0,.85,.45) forwards; }
  .orb.red {
    background:radial-gradient(circle at 35% 35%,#fff,#ff2d3d 42%,#6d0713 100%);
    box-shadow:0 0 26px 10px rgba(255,45,61,.7);
    animation:inR .52s cubic-bezier(.45,0,.85,.45) forwards; }
  @keyframes inL {
    0%   { opacity:0; transform:translateX(-300px) scale(.35); }
    20%  { opacity:1; }
    100% { opacity:1; transform:translateX(-15px) scale(1.2); } }
  @keyframes inR {
    0%   { opacity:0; transform:translateX(300px) scale(.35); }
    20%  { opacity:1; }
    100% { opacity:1; transform:translateX(15px) scale(1.2); } }
  .flash { position:absolute; left:50%; top:50%; width:10px; height:10px;
    margin:-5px 0 0 -5px; border-radius:50%; background:#fff; opacity:0;
    animation:flash .3s .5s ease-out forwards; }
  @keyframes flash {
    0%   { opacity:0; transform:scale(.4); }
    35%  { opacity:1; transform:scale(7); }
    100% { opacity:0; transform:scale(15); } }
  .beam { position:absolute; left:50%; top:50%; height:26px; width:0;
    margin-top:-13px; border-radius:13px; opacity:0;
    background:linear-gradient(90deg,
      rgba(168,85,247,0) 0%, rgba(168,85,247,.85) 12%,
      #fff 46%, #f5e9ff 54%, rgba(168,85,247,.85) 88%, rgba(168,85,247,0) 100%);
    box-shadow:0 0 34px 14px rgba(168,85,247,.72),
               0 0 90px 34px rgba(124,58,237,.42);
    animation:lance .55s .62s cubic-bezier(.2,.7,.3,1) forwards; }
  @keyframes lance {
    0%   { opacity:0; width:0;    left:50%;  transform:translateX(-50%) scaleY(.25); }
    18%  { opacity:1; transform:translateX(-50%) scaleY(1); }
    55%  { opacity:1; width:150%; left:50%;  transform:translateX(-50%) scaleY(1); }
    100% { opacity:0; width:190%; left:112%; transform:translateX(-50%) scaleY(.6); } }
  .ring { position:absolute; left:50%; top:50%; width:40px; height:40px;
    margin:-20px 0 0 -20px; border-radius:50%; opacity:0;
    border:2px solid rgba(196,142,255,.9);
    animation:ring .5s .66s ease-out forwards; }
  @keyframes ring {
    0%   { opacity:.95; transform:scale(.3); }
    100% { opacity:0;   transform:scale(6); } }
  .channel { position:absolute; left:50%; top:50%; width:340px; height:340px;
    margin:-170px 0 0 -170px; object-fit:contain; opacity:0; pointer-events:none;
    mix-blend-mode:screen; animation:chan .72s ease-out forwards; }
  @keyframes chan {
    0%   { opacity:0; transform:scale(.7); }
    18%  { opacity:1; transform:scale(1); }
    62%  { opacity:1; transform:scale(1.06); }
    100% { opacity:0; transform:scale(1.15); } }
  /* When the clip is in play the orbs stand down and every beat shifts out
     to land on the clip's starburst at ~2.2s. */
  .fx.hasvideo .orb { display:none; }
  .fx.hasvideo .channel { animation:chanv 2.38s linear forwards; }
  @keyframes chanv {
    0%   { opacity:0; transform:scale(.82); }
    7%   { opacity:1; transform:scale(1); }
    88%  { opacity:1; transform:scale(1.05); }
    100% { opacity:0; transform:scale(1.14); } }
  .fx.hasvideo .flash { animation-delay:2.06s; }
  .fx.hasvideo .beam  { animation-delay:2.16s; }
  .fx.hasvideo .ring  { animation-delay:2.2s; }

  /* ---- tombstone */
  .stone { display:none; align-items:center; gap:10px; padding:11px 15px;
    border:1px solid #3b2d55; border-radius:10px; background:#170f24;
    color:var(--dim); font-size:13.5px; margin-bottom:18px; }
  .stone.on { display:flex; animation:fadein .3s ease-out; }
  @keyframes fadein { from { opacity:0; transform:translateY(-5px); }
                      to   { opacity:1; } }
  .stone .dot { width:7px; height:7px; border-radius:50%; background:var(--purple);
    box-shadow:0 0 9px 2px rgba(168,85,247,.85); flex:none; }
  .stone b { color:#c9a6ff; font-weight:600; }
  .stone .score { margin-left:auto; font-variant-numeric:tabular-nums;
    color:#7d7395; font-size:12.5px; }
  .stone a { color:var(--dim); text-decoration:underline; cursor:pointer;
    font-size:12.5px; }
  .stone a:hover { color:var(--ink); }
</style></head><body><main>
  <h1>LinkedInDestroyer</h1>
  <p class="sub">Paste a LinkedIn post. Scored locally &mdash; slop gets the
  Hollow Purple.</p>
  <textarea id="t" placeholder="Paste the post here..." autofocus></textarea>
  <button id="b" onclick="go()">Analyze</button>
  <div id="out"></div>
</main>
<svg width="0" height="0" style="position:absolute">
  <filter id="shred" x="-25%" y="-25%" width="150%" height="150%">
    <feTurbulence type="fractalNoise" baseFrequency="0.014 0.045"
                  numOctaves="3" seed="7" result="noise"/>
    <feDisplacementMap in="SourceGraphic" in2="noise" scale="0"
                       xChannelSelector="R" yChannelSelector="G">
      <animate attributeName="scale" from="0" to="105" dur="0.78s"
               begin="indefinite" fill="freeze" id="shredAnim"/>
    </feDisplacementMap>
  </filter>
</svg>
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
  '<div class="flash"></div><div class="ring"></div><div class="beam"></div>';

/* Probe once: does the server have the Gojo clip? 404 -> CSS orbs. */
let hasVideo = false;
(function(){
  const v = document.createElement('video');
  v.muted = true; v.preload = 'auto'; v.src = '/clip';
  v.addEventListener('loadeddata', () => { hasVideo = true; }, {once:true});
  v.load();
})();

/* Invalidates the pending shred/cleanup timers of an earlier analysis so a
   re-run can't disintegrate the new card with the old verdict's timers. */
let runToken = 0;

function bar(k, v, flagged, good, threshold){
  const tick = (threshold != null && threshold <= 1)
    ? '<div class="tick" style="left:'+(threshold*100)+'%" title="fires at '+
      threshold.toFixed(2)+'"></div>'
    : '';
  return '<div class="row"><div class="top"><span class="name">'+NAMES[k]+
         '</span><span class="val">'+v.toFixed(2)+'</span></div>'+
         '<div class="track"><div class="fill'+(flagged?' hit':'')+
         (good?' good':'')+'" style="width:'+(v*100)+'%"></div>'+tick+
         '</div></div>';
}

function resetShred(){
  try { document.getElementById('shredAnim').endElement(); } catch(e) {}
  document.querySelector('#shred feDisplacementMap').setAttribute('scale','0');
}

function fire(worstName, worstScore){
  const my = ++runToken;
  const stage = document.getElementById('stage');
  const post  = document.getElementById('post');
  const fx    = document.getElementById('fx');
  resetShred();
  fx.innerHTML = FX_HTML;
  if(hasVideo){
    fx.classList.add('hasvideo');
    const v = fx.querySelector('video');
    if(v){ try { v.currentTime = 0; v.play(); } catch(e) {} }
  }
  fx.classList.add('on');
  const shredAt = hasVideo ? 2260 : 700;
  const doneAt  = hasVideo ? 2960 : 1400;
  setTimeout(() => {
    if(my !== runToken) return;
    document.getElementById('shredAnim').beginElement();
    post.classList.add('dissolving');
    stage.classList.add('collapsing');
  }, shredAt);
  setTimeout(() => {
    if(my !== runToken) return;
    post.style.display = 'none';
    fx.classList.remove('on');
    document.getElementById('stone').classList.add('on');
  }, doneAt);
}

function showAnyway(){
  runToken++;
  const stage = document.getElementById('stage');
  const post  = document.getElementById('post');
  const fx    = document.getElementById('fx');
  document.getElementById('stone').classList.remove('on');
  post.style.display = '';
  post.classList.remove('dissolving');
  stage.classList.remove('collapsing');
  stage.style.maxHeight = 'none';
  fx.classList.remove('on'); fx.classList.remove('hasvideo');
  fx.innerHTML = '';
  resetShred();
}

async function go(){
  const text = document.getElementById('t').value;
  const out = document.getElementById('out');
  const btn = document.getElementById('b');
  runToken++;
  resetShred();
  if(!text.trim()){ out.innerHTML = ''; return; }
  btn.disabled = true; btn.textContent = 'Analyzing...';
  try {
    const r = await fetch('/score', {method:'POST', body:text});
    const d = await r.json();
    if(d.error){ out.innerHTML = '<p class="err">'+d.error+'</p>'; return; }

    const entries = Object.entries(d.scores);
    const keep = entries.filter(([k]) => KEEP.includes(k));
    const nuke = entries.filter(([k]) => !KEEP.includes(k));
    // The tombstone names the axis that actually FIRED (crossed its own
    // threshold), not merely the highest number -- a 0.85 that fires at 0.93
    // must never outrank a 0.78 that fired at 0.71.
    const fired = nuke.filter(([k]) => d.flagged[k]).sort((a,b) => b[1]-a[1]);
    const worst = fired.length ? fired[0] : nuke.sort((a,b) => b[1]-a[1])[0];
    const best  = keep.sort((a,b) => b[1]-a[1])[0];

    let h;
    if(d.is_slop){
      h = '<div class="verdict nuke">NUKED &mdash; '+NAMES[worst[0]]+' '+
          worst[1].toFixed(2)+'</div>';
    } else {
      h = '<div class="verdict clean">Kept'+(best && best[1] > 0.5
          ? ' &mdash; reads as '+NAMES[best[0]].toLowerCase() : '')+'</div>';
    }

    h += '<div class="stage" id="stage">'+
         '<div class="post'+(d.is_slop ? '' : ' kept')+'" id="post">'+
         '<div class="body"></div></div>'+
         '<div class="fx" id="fx"></div></div>'+
         '<div class="stone" id="stone"><span class="dot"></span>'+
         '<span>Nuked &mdash; <b></b></span><span class="score"></span>'+
         '<a onclick="showAnyway()">show anyway</a></div>';

    h += '<div class="group">Worth keeping</div>';
    for(const [k,v] of keep) h += bar(k, v, false, true, null);
    h += '<div class="group">Slop</div>';
    for(const [k,v] of nuke)
      h += bar(k, v, d.flagged[k], false, (d.thresholds || {})[k]);
    h += '<p class="hint">Green bars are reasons to keep a post. Each slop bar '+
         'has a tick at its firing point &mdash; a bar turns purple and nukes '+
         'the post only when it passes its own tick, so a 0.78 can fire while '+
         'a 0.85 on a stricter axis does not. Scores are independent &mdash; '+
         'a post can be a real milestone <em>and</em> engagement bait at once.</p>';
    out.innerHTML = h;

    /* The post text goes in via textContent, never innerHTML. */
    out.querySelector('#post .body').textContent = text.trim();
    if(d.is_slop){
      out.querySelector('#stone b').textContent = NAMES[worst[0]];
      out.querySelector('#stone .score').textContent = worst[1].toFixed(2);
      setTimeout(() => fire(NAMES[worst[0]], worst[1]), 350);
    }
  } catch(e){ out.innerHTML = '<p class="err">'+e+'</p>'; }
  finally { btn.disabled = false; btn.textContent = 'Analyze'; }
}
document.getElementById('t').addEventListener('keydown', e => {
  if((e.metaKey || e.ctrlKey) && e.key === 'Enter') go();
});
</script></body></html>"""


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
                    "thresholds": clf.model.thresholds,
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
