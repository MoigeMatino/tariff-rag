"""Writes a draft transcript of the poster's label/value sections to data/transcript/extracted.json.

The poster layout (columns, heading colours, regions to leave to hand transcription) is read from
the "layout" entry in data/source.json, so this script holds nothing specific to one bank.

The draft is never used directly. A person corrects it against the rendered poster into
data/transcript/tariff_guide.json; `make extraction-report` then shows how much was corrected.
"""

import json
from pathlib import Path

import pymupdf

from tariff_rag.extraction import Line, PosterColumn, Style, extract

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "transcript" / "extracted.json"


def page_lines(page: pymupdf.Page) -> list[Line]:
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            text = "".join(s["text"] for s in spans)
            if not text.strip():
                continue
            first = spans[0]
            x0, y0, x1, y1 = line["bbox"]
            lines.append(
                Line(
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    text=text,
                    bold="Bold" in first["font"],
                    size=first["size"],
                    color=first["color"],
                    runs=tuple((s["bbox"][0], s["text"]) for s in spans),
                )
            )
    return lines


def main() -> None:
    source = json.loads((ROOT / "data" / "source.json").read_text())
    layout = source["layout"]
    page = pymupdf.open(ROOT / "data" / "raw" / source["filename"])[0]
    sections = extract(
        page_lines(page),
        columns=[PosterColumn(**c) for c in layout["columns"]],
        style=Style(heading_colors=tuple(int(c, 16) for c in layout["heading_colors"])),
        exclude=[tuple(r["region"]) for r in layout["hand_transcribed"]],
    )
    transcript = {
        "source_sha256": source["sha256"],
        "page_size": [round(page.rect.width, 2), round(page.rect.height, 2)],
        "sections": sections,
    }
    OUT.write_text(json.dumps(transcript, indent=2, ensure_ascii=False) + "\n")
    n_rows = sum(len(s["rows"]) for s in sections)
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(sections)} sections, {n_rows} rows.")


if __name__ == "__main__":
    main()
