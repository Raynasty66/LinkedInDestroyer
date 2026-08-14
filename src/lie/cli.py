"""LinkedInDestroyer CLI.

Build the model:  lie feed  ->  lie label  ->  lie train  ->  lie export
Use it:           the Chrome extension (extension/), or `lie score` here.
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

FEED_PATH = Path("data/raw/feed.jsonl")
LABELS_PATH = Path("data/labeled/labels.jsonl")
MODEL_PATH = Path("models/slop.joblib")


@app.command()
def feed(
    target: int = typer.Option(300, help="How many new posts to collect."),
    out: Path = typer.Option(FEED_PATH),
):
    """Collect real posts from your own LinkedIn feed via a real browser.

    Opens Chromium; sign in once and the session is saved for later runs.
    Everything stays on this machine.
    """
    from .collect import collect_linkedin

    collect_linkedin(out, target=target)


@app.command()
def label(
    posts_path: Path = typer.Option(FEED_PATH),
    out: Path = typer.Option(LABELS_PATH),
    limit: int = typer.Option(0, help="Label only the first N (0 = all)."),
    batch_id: str = typer.Option("", help="Resume collection of an existing batch."),
):
    """Score the collected posts with Claude. ONE-TIME build step."""
    from .corpus import Post
    from .label import collect, submit, wait

    if not posts_path.exists():
        raise typer.Exit(f"No posts at {posts_path}. Run `lie feed` first.")

    posts = []
    with posts_path.open(encoding="utf-8") as fh:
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
def export(
    model_path: Path = typer.Option(MODEL_PATH),
    out: Path = typer.Option(Path("extension/model"), help="Artifact directory."),
):
    """Export the model for the Chrome extension (ONNX + vocab + head)."""
    from .export import export as run_export

    if not model_path.exists():
        raise typer.Exit(f"No model at {model_path}. Run `lie train` first.")
    run_export(model_path, out)


if __name__ == "__main__":
    app()
