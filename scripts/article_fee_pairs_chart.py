"""Figure for article 03: the same job costs different amounts depending on how you do it.

    uv run python scripts/article_fee_pairs_chart.py

Looks up each fee in the reviewed transcript of the tariff guide (no figure is typed in by hand),
prints them, and writes docs/articles/images/fee-pairs.svg, sized for LinkedIn and X (1200x675).
No Claude calls.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from pathlib import Path

from tariff_rag.chunking import chunk_transcript
from tariff_rag.transcript import load_transcript

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "articles" / "images" / "fee-pairs.svg"

# Validated with the dataviz palette checker: categorical slots 1 and 2, light surface. The
# orange is under 3:1 against white, so every bar also carries its name and amount in text.
CHEAP, DEAR = "#257de0", "#f47230"
INK, MUTED, RULE = "#191919", "#666666", "#e6e6e6"

W, H = 1200, 675
LABEL_X, BAR_X, BAR_MAX = 64, 330, 690
BAR_H, GAP = 26, 12

# (job, (section, service, label) for the cheaper way, the same for the dearer way)
PAIRS = [
    (
        "Send KES 50,000 to another bank",
        ("Pesalink Online/Mobile", "Above 10,000", "Pesalink in the app"),
        ("Pesalink Manual", "Manual -All amounts", "Pesalink at the branch"),
    ),
    (
        "Take cash out with your debit card",
        ("Debit Cards", "ATM withdrawal (Own ATM)", "NCBA's own ATM"),
        ("Debit Cards", "ATM withdrawal VISA", "Another bank's Visa ATM"),
    ),
    (
        "Send money abroad",
        (
            "Fund Transfers Outgoing",
            "Online/Mobile International Transfer",
            "Online or in the app",
        ),
        ("Fund Transfers Outgoing", "Manual International Transfer", "At the branch"),
    ),
]


@dataclass
class Way:
    label: str
    charge: str
    kes: int


def fees() -> dict[tuple[str, str], str]:
    """Every (section, service) -> charge in the transcript."""
    table: dict[tuple[str, str], str] = {}
    for chunk in chunk_transcript(load_transcript()):
        section = ""
        for line in chunk.text.splitlines():
            if line.startswith("Section: "):
                section = line.removeprefix("Section: ")
            m = re.match(r"Service: (.*) \| Charge: (.*)$", line)
            if m:
                table[(section, m.group(1))] = m.group(2)
    return table


def kes(charge: str) -> int:
    m = re.fullmatch(r"KES\.? ([\d,]+)", charge.strip())
    if not m:
        raise ValueError(f"not a flat KES fee: {charge!r}")
    return int(m.group(1).replace(",", ""))


def way(table, spec) -> Way:
    section, service, label = spec
    charge = table[(section, service)]
    return Way(label, charge, kes(charge))


def text(tx, ty, s, size=18, fill=INK, anchor="start", weight=400) -> str:
    return (
        f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{escape(s)}</text>'
    )


def bar(y: float, width: float, colour: str) -> str:
    # Square at the baseline, 4px rounded at the data end.
    r = 4
    return (
        f'<path d="M{BAR_X},{y} h{width - r:.1f} a{r},{r} 0 0 1 {r},{r} v{BAR_H - 2 * r} '
        f'a{r},{r} 0 0 1 -{r},{r} h-{width - r:.1f} z" fill="{colour}"/>'
    )


def difference(cheap: Way, dear: Way) -> str:
    ratio = dear.kes / cheap.kes
    if ratio == int(ratio):
        return f"{int(ratio)}\u00d7 the fee"
    return f"KES {dear.kes - cheap.kes:,} more"


def svg(rows: list[tuple[str, Way, Way]]) -> str:
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'font-family="Figtree, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif">',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
        text(LABEL_X, 78, "The same job, different prices", size=36, weight=700),
        text(
            LABEL_X,
            114,
            "Fees from NCBA Bank Kenya's published tariff guide (NCBA TARIFF/05/26)",
            size=20,
            fill=MUTED,
        ),
    ]
    # Legend: identity in words as well as colour.
    lx = LABEL_X
    for colour, name in ((CHEAP, "Cheaper way"), (DEAR, "Dearer way")):
        parts.append(f'<rect x="{lx}" y="140" width="16" height="16" rx="3" fill="{colour}"/>')
        parts.append(text(lx + 24, 154, name, size=17, fill=MUTED))
        lx += 170

    top = 215
    row_h = 2 * BAR_H + GAP + 84
    for i, (job, cheap, dear) in enumerate(rows):
        y = top + i * row_h
        if i:
            parts.append(
                f'<line x1="{LABEL_X}" y1="{y - 40}" x2="{W - LABEL_X}" y2="{y - 40}" '
                f'stroke="{RULE}" stroke-width="1"/>'
            )
        parts.append(text(LABEL_X, y, job, size=23, weight=700))
        parts.append(
            text(W - LABEL_X, y, difference(cheap, dear), size=21, weight=700, anchor="end")
        )
        # Each row is scaled to its own dearer fee: compare the two bars within a row.
        for j, (w, colour) in enumerate(((cheap, CHEAP), (dear, DEAR))):
            by = y + 18 + j * (BAR_H + GAP)
            length = max(8.0, BAR_MAX * w.kes / dear.kes)
            parts.append(bar(by, length, colour))
            parts.append(text(BAR_X + length + 12, by + 19, f"KES {w.kes:,}", size=19, weight=700))
            parts.append(text(BAR_X - 16, by + 19, w.label, size=17, fill=INK, anchor="end"))

    parts.append(
        text(
            LABEL_X,
            H - 28,
            "Bars compare the two ways within each row; each row has its own scale. "
            "github.com/MoigeMatino/tariff-rag",
            size=15,
            fill=MUTED,
        )
    )
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    table = fees()
    rows = [(job, way(table, a), way(table, b)) for job, a, b in PAIRS]
    for job, cheap, dear in rows:
        print(f"{job}: {cheap.label} {cheap.charge} | {dear.label} {dear.charge}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg(rows))
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
