"""Compares the extractor's draft with the corrected transcript and writes reports/extraction.md."""

import json
from pathlib import Path

from tariff_rag.extraction import compare

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    extracted = json.loads((ROOT / "data" / "transcript" / "extracted.json").read_text())
    final = json.loads((ROOT / "data" / "transcript" / "tariff_guide.json").read_text())
    c = compare(extracted["sections"], final["sections"])
    hand_rows = sum(len(s["rows"]) for s in final["sections"] if s["id"] in c.hand_only_sections)
    lines = [
        "# Extraction report",
        "",
        "How much of the position-based extractor's draft (`data/transcript/extracted.json`) "
        "survived a person's correction against the rendered poster "
        "(`data/transcript/tariff_guide.json`).",
        "",
        "| Measure | Count |",
        "|---|---|",
        f"| Rows extracted automatically | {c.extracted_rows} |",
        f"| Kept unchanged | {c.kept} ({c.kept / c.extracted_rows:.0%}) |",
        f"| Corrected or removed | {c.extracted_rows - c.kept} |",
        f"| Sections whose column headers were corrected | {len(c.renamed_columns)} |",
        f"| Rows transcribed by hand (sections the extractor skips) | {hand_rows} |",
        f"| Rows in the corrected transcript | {c.final_rows} |",
        "",
        "## Extracted rows that needed correction",
        "",
    ]
    for section_id, rows in c.changed.items():
        lines.append(f"- `{section_id}`")
        lines += [f"  - `{r}`" for r in rows]
    if not c.changed:
        lines.append("- none")
    lines += ["", "## Sections whose column headers were corrected", ""]
    lines += [f"- `{s}`" for s in c.renamed_columns] or ["- none"]
    lines += ["", "## Sections transcribed by hand", ""]
    lines += [f"- `{s}`" for s in c.hand_only_sections] or ["- none"]
    out = ROOT / "reports" / "extraction.md"
    out.write_text("\n".join(lines) + "\n")
    print(out.read_text())


if __name__ == "__main__":
    main()
