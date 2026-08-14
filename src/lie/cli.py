"""LinkedInDestroyer CLI.

Build once:   lie corpus  ->  lie label  ->  lie train
Use forever:  lie predict / lie score
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

app = typer.Typer(
    add_completion=False,
    help="Multi-label slop classifier for LinkedIn posts.",
    no_args_is_help=True,
)

CORPUS_PATH = Path("data/raw/corpus.jsonl")
LABELS_PATH = Path("data/labeled/labels.jsonl")
MODEL_PATH = Path("models/slop.joblib")


@app.command()
def corpus(
    limit: int = typer.Option(0, help="Cap posts per source (0 = all)."),
    out: Path = typer.Option(CORPUS_PATH, help="Where to write the corpus."),
):
    """Fetch and normalize the public LinkedIn post corpora."""
    from .corpus import SOURCES, load_source

    out.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with out.open("w", encoding="utf-8") as fh:
        for name, spec in SOURCES.items():
            typer.echo(f"{name}: {spec['note']}")
            posts = load_source(name, limit=limit or None)
            for post in posts:
                fh.write(json.dumps(post.to_dict(), ensure_ascii=False) + "\n")
            typer.echo(f"  -> {len(posts)} usable posts")
            total += len(posts)

    typer.echo(f"\n{total} posts -> {out}")


@app.command()
def feed(
    target: int = typer.Option(300, help="How many new posts to collect."),
    out: Path = typer.Option(Path("data/raw/feed.jsonl")),
    headless: bool = typer.Option(False, help="Hide the browser (can't sign in)."),
):
    """Collect real posts from your own LinkedIn feed via a real browser.

    Opens Chromium; sign in once and the session is saved for later runs.
    Everything stays on this machine.
    """
    from .collect import collect_linkedin

    collect_linkedin(out, target=target, headless=headless)


@app.command()
def lunatics(
    target: int = typer.Option(200, help="How many text posts to collect."),
    out: Path = typer.Option(Path("data/raw/lunatics.jsonl")),
    subreddit: str = typer.Option("LinkedInLunatics"),
):
    """Collect posts from r/LinkedInLunatics (no API key needed)."""
    from .collect import collect_reddit

    collect_reddit(out, target=target, subreddit=subreddit)


@app.command()
def label(
    corpus_path: Path = typer.Option(CORPUS_PATH),
    out: Path = typer.Option(LABELS_PATH),
    limit: int = typer.Option(0, help="Label only the first N (0 = all)."),
    batch_id: str = typer.Option("", help="Resume collection of an existing batch."),
):
    """Score the corpus with Claude. ONE-TIME build step; not used at runtime."""
    from .corpus import Post
    from .label import collect, submit, wait

    if not corpus_path.exists():
        raise typer.Exit(f"No corpus at {corpus_path}. Run `lie corpus` first.")

    posts = []
    with corpus_path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                posts.append(Post(**json.loads(line)))
    if limit:
        posts = posts[:limit]

    if not batch_id:
        typer.echo(f"Submitting {len(posts)} posts as one batch...")
        batch_id = submit(posts)
        typer.echo(f"batch: {batch_id}\n")

    typer.echo("Waiting (batches usually finish well inside an hour)...")
    wait(batch_id)

    typer.echo("\nCollecting results...")
    written = collect(batch_id, posts, out)
    typer.echo(f"{written} labeled rows -> {out}")


@app.command()
def annotate(
    posts: Path = typer.Option(Path("data/raw/feed.jsonl"), help="Posts to label."),
    gold: Path = typer.Option(Path("data/labeled/gold.jsonl")),
    limit: int = typer.Option(80, help="How many to queue this session."),
    port: int = typer.Option(8001),
):
    """Hand-label a sample of posts to check Claude's labeling against."""
    from .annotate import serve

    if not posts.exists():
        raise typer.Exit(f"No posts at {posts}. Run `lie feed` first.")
    serve(posts, gold, port=port, limit=limit)


@app.command()
def train(
    labels_path: Path = typer.Option(LABELS_PATH),
    out: Path = typer.Option(MODEL_PATH),
    test_size: float = typer.Option(0.2),
):
    """Train the classifier from labels.jsonl."""
    from .train import train as run_train

    if not labels_path.exists():
        raise typer.Exit(f"No labels at {labels_path}. Run `lie label` first.")
    run_train(labels_path, out, test_size=test_size)


@app.command()
def score(
    text: str = typer.Argument("", help="Post text. Omit to read stdin."),
    model_path: Path = typer.Option(MODEL_PATH),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON."),
):
    """Score a single post. Runs entirely offline."""
    from .predict import Classifier

    body = text or sys.stdin.read()
    if not body.strip():
        raise typer.Exit("No input.")

    verdict = Classifier(model_path).score(body)
    if verdict is None:
        raise typer.Exit("Post too short to score.")

    if as_json:
        typer.echo(
            json.dumps(
                {
                    "is_slop": verdict.is_slop,
                    "scores": verdict.scores,
                    "flagged": verdict.flagged,
                },
                indent=2,
            )
        )
    else:
        typer.echo(str(verdict))


@app.command()
def predict(
    path: Path = typer.Argument(..., help="JSONL with a 'text' field per line."),
    model_path: Path = typer.Option(MODEL_PATH),
    only_slop: bool = typer.Option(False, help="Print only flagged posts."),
):
    """Score a file of posts."""
    from .predict import Classifier

    texts = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                row = json.loads(line)
                texts.append(row.get("text", ""))

    for verdict in Classifier(model_path).score_many(texts):
        if only_slop and not verdict.is_slop:
            continue
        preview = verdict.text[:70].replace("\n", " ")
        typer.echo(f"{verdict}  | {preview}...")


@app.command()
def paste(
    model_path: Path = typer.Option(MODEL_PATH),
    port: int = typer.Option(8000),
    no_browser: bool = typer.Option(False, help="Don't auto-open the browser."),
):
    """Open a local page where you paste a post and see the scores."""
    from .app import serve

    serve(model_path, port=port, open_browser=not no_browser)


@app.command()
def watch(
    model_path: Path = typer.Option(MODEL_PATH),
    poll: float = typer.Option(1.2, help="Seconds between feed scans."),
):
    """Open LinkedIn and hollow-purple slop live while you scroll.

    Uses the same saved browser session as `lie feed`. No OCR, no extension:
    post text is read from the page DOM and the effect is injected in place.
    """
    from .watch import watch as run_watch

    if not model_path.exists():
        raise typer.Exit(f"No model at {model_path}. Run `lie train` first.")
    run_watch(model_path, poll=poll)


@app.command()
def inspect(
    model_path: Path = typer.Option(MODEL_PATH),
):
    """Show what the trained model learned and how well it scores."""
    from .train import SlopModel, top_features

    model = SlopModel.load(model_path)
    typer.echo(f"encoder: {model.encoder_name}")
    typer.echo(f"trained on: {model.n_train} posts\n")

    for key in model.classifiers:
        metrics = model.metrics.get(key, {})
        typer.echo(
            f"{key}  (threshold {model.thresholds[key]:.2f})  "
            f"AP={metrics.get('average_precision', float('nan')):.3f}  "
            f"F1={metrics.get('f1_at_default_threshold', float('nan')):.3f}"
        )
        for name, weight in top_features(model, key, n=6):
            typer.echo(f"    {weight:+.3f}  {name}")
        typer.echo("")


if __name__ == "__main__":
    app()
