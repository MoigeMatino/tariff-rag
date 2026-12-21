"""Figure for article 02: can a similarity cutoff tell answerable questions from unanswerable ones?

    uv run python scripts/article_threshold_chart.py

Scores every eval question with the vector retriever (top-1 cosine similarity, the precomputed
index), prints the numbers the article quotes, and writes
docs/articles/images/threshold-scores.svg. No Claude calls; nothing is downloaded if the
embedding model is already cached.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

from tariff_rag.chunking import chunk_transcript
from tariff_rag.embeddings import FastEmbedder
from tariff_rag.index import load_index
from tariff_rag.retrieval import VectorRetriever
from tariff_rag.transcript import load_transcript

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "articles" / "images" / "threshold-scores.svg"

# Validated with the dataviz palette checker: categorical slots 1 and 2, light surface. The
# orange is under 3:1 against white, so each row is also labelled in text.
REAL, UNANSWERABLE = "#257de0", "#f47230"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"

W, H = 960, 420
LEFT, RIGHT = 190, 40
X_MIN, X_MAX = 0.55, 0.85
ROW_Y = {"answerable": 175, "fallback": 300}
R = 7


def x(score: float) -> float:
    return LEFT + (score - X_MIN) / (X_MAX - X_MIN) * (W - LEFT - RIGHT)


def scores() -> list[tuple[float, str, str, str]]:
    chunks = chunk_transcript(load_transcript())
    embedder = FastEmbedder()
    retriever = VectorRetriever(chunks, embedder, load_index(chunks, embedder.name))
    rows = []
    for name in ("questions.json", "customer_questions.json"):
        for q in json.loads((ROOT / "eval" / name).read_text())["questions"]:
            top = retriever.search(q["question"], 1)[0]
            rows.append((top.score, q["type"], q["id"], q["question"]))
    return sorted(rows)


def place(points: list[float], base_y: float) -> list[tuple[float, float]]:
    """Dots that would overlap move up or down in turn, so every question stays visible."""
    placed: list[tuple[float, float]] = []
    for score in points:
        cx = x(score)
        level = 0
        while any(abs(cx - px) < 2 * R + 2 and py == base_y + offset(level) for px, py in placed):
            level += 1
        placed.append((cx, base_y + offset(level)))
    return placed


def offset(level: int) -> float:
    step = 2 * R + 3
    return 0 if level == 0 else ((level + 1) // 2) * step * (-1 if level % 2 else 1)


def text(tx, ty, s, size=15, fill=INK, anchor="start", weight=400) -> str:
    return (
        f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{escape(s)}</text>'
    )


def svg(rows) -> str:
    answerable = [s for s, t, _, _ in rows if t == "answerable"]
    fallback = [s for s, t, _, _ in rows if t != "answerable"]
    cutoff = max(fallback)
    below = sum(s <= cutoff for s in answerable)
    by_id = {i: s for s, _, i, _ in rows}

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'font-family="Figtree, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif">',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
        text(
            32,
            44,
            "A similarity cutoff can't separate answerable from unanswerable questions",
            size=21,
            weight=700,
        ),
        text(
            32,
            70,
            "Score of the best-matching chunk for each test question "
            "(bge-small-en-v1.5, cosine similarity)",
            size=15,
            fill=MUTED,
        ),
    ]
    # Grid and axis.
    for i in range(7):
        v = X_MIN + i * 0.05
        gx = x(v)
        parts.append(
            f'<line x1="{gx:.1f}" y1="120" x2="{gx:.1f}" y2="345" '
            f'stroke="{GRID}" stroke-width="1"/>'
        )
        parts.append(text(gx, 368, f"{v:.2f}", size=13, fill=MUTED, anchor="middle"))
    parts.append(
        text(
            (LEFT + W - RIGHT) / 2,
            396,
            "Similarity of the best match (higher means closer)",
            size=13,
            fill=MUTED,
            anchor="middle",
        )
    )
    # Row labels: identity in words, not colour alone.
    parts.append(
        text(LEFT - 18, ROW_Y["answerable"] - 3, "Answerable", size=15, anchor="end", weight=600)
    )
    parts.append(
        text(
            LEFT - 18,
            ROW_Y["answerable"] + 16,
            f"{len(answerable)} questions",
            size=13,
            fill=MUTED,
            anchor="end",
        )
    )
    parts.append(
        text(
            LEFT - 18, ROW_Y["fallback"] - 3, "Not in the guide", size=15, anchor="end", weight=600
        )
    )
    parts.append(
        text(
            LEFT - 18,
            ROW_Y["fallback"] + 16,
            f"{len(fallback)} questions",
            size=13,
            fill=MUTED,
            anchor="end",
        )
    )
    # The cutoff that would reject every unanswerable question.
    cx = x(cutoff)
    parts.append(
        f'<line x1="{cx:.1f}" y1="110" x2="{cx:.1f}" y2="345" stroke="{INK}" '
        f'stroke-width="1.5" stroke-dasharray="5 4"/>'
    )
    parts.append(f'<rect x="{cx + 3:.1f}" y="97" width="200" height="38" fill="#ffffff"/>')
    parts.append(
        text(
            cx + 8, 112, f"Cutoff at {cutoff:.3f} rejects all {len(fallback)}", size=13, weight=600
        )
    )
    parts.append(text(cx + 8, 128, f"and {below} of {len(answerable)} real questions", size=13))
    # Dots, with a 2px white ring so close dots stay distinct.
    for kind, colour in (("answerable", REAL), ("fallback", UNANSWERABLE)):
        pts = [s for s, t, _, _ in rows if (t == "answerable") == (kind == "answerable")]
        for px, py in place(pts, ROW_Y[kind]):
            parts.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{R}" fill="{colour}" '
                f'stroke="#ffffff" stroke-width="2"/>'
            )
    # The fixed-deposit pair.
    c09, q12 = by_id["c09"], by_id["q12"]
    parts.append(
        text(
            x(c09),
            ROW_Y["answerable"] + 38,
            f"Break a fixed deposit early? {c09:.3f}",
            size=13,
            fill=INK,
        )
    )
    parts.append(
        text(
            x(q12) - 12,
            ROW_Y["fallback"] + 34,
            f"Fixed deposit interest rate? {q12:.3f}",
            size=13,
            fill=INK,
            anchor="end",
        )
    )
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    rows = scores()
    answerable = [s for s, t, _, _ in rows if t == "answerable"]
    fallback = [s for s, t, _, _ in rows if t != "answerable"]
    cutoff = max(fallback)
    print(f"all scores: {rows[0][0]:.3f} to {rows[-1][0]:.3f}")
    print(f"answerable {len(answerable)}: {min(answerable):.3f} to {max(answerable):.3f}")
    print(f"not in the guide {len(fallback)}: {min(fallback):.3f} to {cutoff:.3f}")
    print(
        f"cutoff above {cutoff:.3f} rejects all unanswerable and "
        f"{sum(s <= cutoff for s in answerable)} of {len(answerable)} answerable"
    )
    print(
        f"cutoff at {min(answerable):.3f} keeps all answerable and rejects "
        f"{sum(s < min(answerable) for s in fallback)} of {len(fallback)} unanswerable"
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg(rows))
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
