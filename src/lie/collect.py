"""Collect real posts by driving a real browser.

There is no usable public corpus of multi-author LinkedIn posts — everything
on the Hub is job listings, profiles, or synthetic generations, and the one
"real" set turned out to be 1,035 posts by a single author. So the data has to
come from a browser that is actually logged in.

Two sources, one mechanism:

  linkedin  your own feed, which is the exact distribution you want to filter
  reddit    r/LinkedInLunatics, which is other people's feeds pre-flagged as
            cringe — good hard positives, useless for the `keep` categories

The browser profile persists under data/browser/, so you sign in once and
every later run reuses the session. Nothing is uploaded anywhere; posts land
in a local JSONL file.

Scrolling is deliberately paced. This is not politeness theater — a tight
scroll loop looks nothing like a human and is the fastest way to get an
account flagged.
"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path

from .corpus import normalize

PROFILE_DIR = Path("data/browser")

# LinkedIn's feed markup is a moving target: CSS-class components, then a
# data-view-name system (verified live 2026-08-13), then -- one day later --
# hashed class names with data-testid/componentkey hooks (verified live
# 2026-08-14). All observed generations are kept as fallback tiers, newest
# first, because the A/B assignment can flip between runs.
#
# Current generation:
#   [data-testid='mainFeed']              the feed list
#   [role='listitem'] + componentkey      one post card
#   [data-testid='expandable-text-box']   the post body text
#   [data-testid='expandable-text-button'] the '...more' expander
POST_SELECTORS = (
    "[data-testid='mainFeed'] [role='listitem']",
    "[data-view-name='feed-full-update']",  # 2026-08-13 generation
    "div.feed-shared-update-v2",            # legacy
    "div[data-urn*='activity']",            # legacy
    "article",                              # legacy
)
TEXT_SELECTORS = (
    "[data-testid='expandable-text-box']",
    "[data-view-name='feed-commentary']",   # 2026-08-13 generation
    "div.update-components-text",           # legacy
    "span.break-words",                     # legacy
)


def _pause(low: float = 1.4, high: float = 3.2) -> None:
    time.sleep(random.uniform(low, high))


def _expand(page) -> None:
    """Click 'see more' so truncated posts yield their full text.

    Worth the extra clicks: the fold is exactly where broetry hides its
    payload, and a post truncated at '…more' is a mislabeled post.

    Done in one JS pass rather than Playwright clicks — there can be a dozen
    per screen, and round-tripping each one is slow enough to be noticeable.
    """
    try:
        page.evaluate(
            """() => {
                const hit = [
                  ...document.querySelectorAll("[data-testid='expandable-text-button']"),
                  ...[...document.querySelectorAll('button, span[role="button"]')]
                    .filter(b => {
                      const t = (b.innerText || '').trim().toLowerCase();
                      return t === '…more' || t === '...more' || t === '… more' ||
                             t === 'see more' || t.endsWith('more') && t.length < 12;
                    }),
                ];
                hit.slice(0, 40).forEach(b => { try { b.click(); } catch (e) {} });
                return hit.length;
            }"""
        )
        time.sleep(0.4)
    except Exception:
        pass


def _harvest(page) -> list[dict]:
    """Pull post text (and attached image URLs) out of the current DOM.

    Returns [{"text": str, "image_urls": [...], "image_alts": [...]}, ...].

    Walks the text components directly -- on the live feed there are more
    commentary nodes than post cards (reposts nest a second commentary inside
    the outer card) so going direct picks up quoted content that a card-first
    walk would flatten into its parent. Each commentary then climbs to its
    enclosing card to find attached media, skipping avatars, reaction icons,
    and anything living in the comment section. Feed images live on
    media.licdn.com as feedshare-* renditions; avatars are profile-* and
    company-logo-* renditions, which is what the URL filter keys on.

    Done in one JS pass: a Python loop over dozens of nodes x images would
    round-trip the CDP connection enough to visibly slow the scroll cadence.
    """
    try:
        rows = page.evaluate(
            """(sels) => {
                const [textSels, cardSels] = sels;
                let nodes = [];
                for (const sel of textSels) {
                    nodes = [...document.querySelectorAll(sel)];
                    if (nodes.length) break;
                }
                // No text component matched; fall back to whole-card text.
                if (!nodes.length) {
                    for (const sel of cardSels) {
                        nodes = [...document.querySelectorAll(sel)];
                        if (nodes.length) break;
                    }
                }
                const cardOf = n => {
                    const li = n.closest("[role='listitem']");
                    if (li) return li;
                    for (const sel of cardSels) {
                        const c = n.closest(sel);
                        if (c) return c;
                    }
                    return n;
                };
                return nodes.map(n => {
                    const text = (n.innerText || '').trim();
                    const urls = [], alts = [];
                    for (const img of cardOf(n).querySelectorAll('img')) {
                        const src = img.currentSrc || img.src || '';
                        if (!src.startsWith('http')) continue;
                        // Avatars (post header, comments, reactions) and UI chrome.
                        if (img.closest("[data-view-name='feed-actor']")) continue;
                        if (img.closest("[data-view-name='comment']")) continue;
                        if (/profile-(displayphoto|framedphoto)|reactions-icons|company-logo|\\.svg($|\\?)/.test(src)) continue;
                        // Anything rendered tiny is an icon, not an attachment.
                        if (img.width && img.width < 100) continue;
                        if (urls.includes(src)) continue;
                        urls.push(src);
                        const alt = (img.alt || '').trim();
                        alts.push(['No alternative text description for this image',
                                   'View image'].includes(alt) ? '' : alt);
                    }
                    return {text, image_urls: urls, image_alts: alts};
                }).filter(r => r.text);
            }""",
            [list(TEXT_SELECTORS), list(POST_SELECTORS)],
        )
        return rows or []
    except Exception:
        return []


def collect_linkedin(out_path: Path, target: int = 300, headless: bool = False) -> int:
    """Scroll your own feed, saving post text as it goes.

    Runs headed by default — you need to see the window to sign in, and a
    visible browser makes it obvious what is being collected.
    """
    from playwright.sync_api import sync_playwright

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    seen: set[str] = set()
    if out_path.exists():
        with out_path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    seen.add(json.loads(line)["text"][:200].lower())
        print(f"{len(seen)} posts already collected; continuing.")

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=headless,
            viewport={"width": 1280, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")
        _pause(2, 4)

        if "/login" in page.url or "/checkpoint" in page.url or "/uas/" in page.url:
            print("\n  Sign in to LinkedIn in the browser window that opened.")
            print("  Collection starts automatically once you reach the feed.")
            print("  (The session is saved, so this is a one-time step.)\n")
            try:
                page.wait_for_url("**/feed/**", timeout=300_000)
            except Exception:
                print("  Timed out waiting for sign-in. Re-run when ready.")
                ctx.close()
                return 0
            _pause(2, 3)

        print(f"Collecting up to {target} posts. Ctrl+C to stop early.\n")
        fh = out_path.open("a", encoding="utf-8")
        new = 0
        stale_rounds = 0
        # Ids are stamped with the run start time. An earlier scheme numbered
        # posts by len(seen), which restarts across runs and silently handed
        # the same id to different posts.
        run_tag = time.strftime("%y%m%d%H%M%S")

        # LinkedIn virtualizes the feed: off-screen posts are removed from the
        # DOM as you scroll, and new ones lazy-load only once you approach the
        # bottom. So a stale round means "nothing new rendered yet", not "feed
        # exhausted" -- be patient, and scroll far enough to trigger the fetch.
        PATIENCE = 20

        try:
            while new < target and stale_rounds < PATIENCE:
                _expand(page)
                before = new

                for row in _harvest(page):
                    raw = row["text"]
                    key = raw[:200].lower()
                    if key in seen:
                        continue
                    seen.add(key)
                    post = normalize(
                        raw,
                        f"feed:{run_tag}:{new + 1}",
                        "linkedin_feed",
                        image_urls=row.get("image_urls"),
                        image_alts=row.get("image_alts"),
                    )
                    if post is None:
                        continue
                    fh.write(json.dumps(post.to_dict(), ensure_ascii=False) + "\n")
                    fh.flush()
                    new += 1
                    if new % 10 == 0:
                        print(f"  {new} collected")
                    if new >= target:
                        break

                if new == before:
                    stale_rounds += 1
                    # Nothing new -- jump to the bottom to force a fetch, and
                    # give the network a longer beat to answer.
                    page.keyboard.press("End")
                    _pause(2.5, 4.5)
                else:
                    stale_rounds = 0
                    page.mouse.wheel(0, random.randint(1400, 2200))
                    _pause()
        except KeyboardInterrupt:
            print("\n  Stopped.")
        finally:
            fh.close()
            ctx.close()

        if stale_rounds >= PATIENCE:
            print("  Feed stopped producing new posts.")
        print(f"\n{new} new posts -> {out_path}")
        return new


UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36"
)


def collect_reddit(
    out_path: Path, target: int = 200, subreddit: str = "LinkedInLunatics",
    headless: bool = False
) -> int:
    """Pull text posts from a subreddit. Best-effort — Reddit fights this.

    Caveats worth knowing before you spend time here:

      * old.reddit.com now requires an account, so this uses www.reddit.com
        and its `shreddit-post` web components.
      * Headless Chromium is blocked outright (403, "blocked by network
        security"), so this runs headed and Reddit still rate-limits it.
      * r/LinkedInLunatics is overwhelmingly screenshots. Text yield is low;
        image URLs are saved for separate OCR.
      * Every post here is a negative example. The subreddit has no genuine
        milestones in it, so it can train the nuke labels but never the keep
        labels — treat it as a hard-positive test set, not a training corpus.
    """
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    text_rows = 0
    image_urls: list[str] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=headless, args=["--disable-blink-features=AutomationControlled"]
        )
        page = browser.new_page(viewport={"width": 1280, "height": 950}, user_agent=UA)
        page.goto(
            f"https://www.reddit.com/r/{subreddit}/top/?t=all",
            wait_until="domcontentloaded",
            timeout=45_000,
        )
        page.wait_for_timeout(4000)

        fh = out_path.open("a", encoding="utf-8")
        stale = 0
        try:
            while text_rows < target and stale < 6:
                cards = page.locator("shreddit-post")
                count = cards.count()
                if count == 0:
                    print("  Reddit returned no posts (gated or rate-limited).")
                    break

                before = text_rows
                for i in range(count):
                    card = cards.nth(i)
                    try:
                        title = card.get_attribute("post-title") or ""
                    except Exception:
                        continue
                    if not title or title[:120] in seen:
                        continue
                    seen.add(title[:120])

                    body = ""
                    for sel in ('div[slot="text-body"]', '[slot="text-body"]', "div.md"):
                        node = card.locator(sel).first
                        try:
                            if node.count():
                                body = node.inner_text(timeout=800)
                                if body.strip():
                                    break
                        except Exception:
                            continue

                    try:
                        href = card.get_attribute("content-href") or ""
                        if any(href.lower().endswith(e)
                               for e in (".jpg", ".png", ".jpeg", ".webp")):
                            image_urls.append(href)
                    except Exception:
                        pass

                    # The Reddit title is the redditor's mockery, not the
                    # LinkedIn post — only selftext is usable as a post example.
                    post = normalize(body, f"reddit:{len(seen)}", "reddit_lunatics")
                    if post is None:
                        continue
                    fh.write(json.dumps(post.to_dict(), ensure_ascii=False) + "\n")
                    fh.flush()
                    text_rows += 1
                    if text_rows >= target:
                        break

                stale = stale + 1 if text_rows == before else 0
                page.mouse.wheel(0, random.randint(1800, 2600))
                _pause(2, 4)
        except KeyboardInterrupt:
            print("\n  Stopped.")
        finally:
            fh.close()
            browser.close()

    if image_urls:
        img_path = out_path.with_name("reddit_images.txt")
        img_path.write_text("\n".join(image_urls), encoding="utf-8")
        print(f"{len(image_urls)} screenshot URLs -> {img_path} (OCR separately)")
    print(f"{text_rows} text posts -> {out_path}")
    return text_rows
