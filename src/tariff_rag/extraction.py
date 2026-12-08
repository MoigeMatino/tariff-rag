"""Draft extraction of fee tables from the poster's text layer, using where each line sits.

The NCBA poster's text layer is clean (no doubled glyphs, no garbled regions; see
reports/inspection.md), but read in plain order it lists a block of labels and then a block of
values, so rows cannot be rebuilt from the text alone. This module rebuilds them from position:

- The page has three poster columns. In each, a line starting left of the column's value edge is a
  label; a line starting at or right of it is a value.
- A bold line in a heading colour starts a new section. A heading with no rows under it (such as
  "TRADE SERVICES", which only introduces the sections below it) is dropped.
- A value line pairs with the label line on the same baseline. If it has none, it pairs with an
  unpaired label line close by (some blocks are printed a few points out of line), and otherwise
  continues the value above it (a fee that wraps onto a second line).
- A label line that follows a label ending mid-phrase ("negotiated and", "Discounting/")
  continues that row, together with any value beside it.
- Otherwise a label line with no value starts the label of the row below it if it itself ends
  mid-phrase ("Guarantee amendment not"), and continues the row above it if not.

The output is a draft: the result is written to data/transcript/extracted.json, and a person
corrects it against the rendered poster into data/transcript/tariff_guide.json. Comparing the two
measures how much the heuristics got right.
"""

import re
from dataclasses import dataclass, field

SAME_LINE = 3.0  # points: label and value lines this close in y share a baseline
NEAR_LINE = 6.0  # points: an offset value line this close still pairs with an unpaired label
CONTINUES = re.compile(r"(\band|\bor|\bof|\bto|\bfor|\bnot|\bin|[/,&-])$", re.IGNORECASE)
# Some lines hold a label and its value in one run of text, separated by a wide space.
MERGED = re.compile(r"^(?P<label>.+?)\s{2,}(?P<value>(KES|Kshs|USD|EUR|GBP|Nil|Free|\d).*)$")


@dataclass(frozen=True)
class Line:
    """One line of text as the PDF draws it, in PDF points (y grows downwards)."""

    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    bold: bool = False
    size: float = 8.7
    color: int = 0
    # Where each text run in the line starts, if known: ((x0, text), ...)
    runs: tuple[tuple[float, str], ...] = ()

    @property
    def y(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass(frozen=True)
class PosterColumn:
    x_min: float
    x_max: float
    value_x: float  # lines starting at or right of this are values


@dataclass(frozen=True)
class Style:
    heading_colors: tuple[int, ...]  # colours used for section headings
    min_heading_size: float = 8.5


@dataclass
class _Row:
    label: list[str] = field(default_factory=list)
    value: list[str] = field(default_factory=list)
    y: float = 0.0


@dataclass
class _Section:
    title: str
    lines: list[Line] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def tidy(text: str) -> str:
    return " ".join(text.split())


def split_merged(line: Line, value_x: float) -> list[Line]:
    """Splits a line that holds both a label and its value into a label line and a value line.

    Two cases: the value is a separate text run starting in the value column, or one run holds
    both, separated by a wide space ("Foreign Postage        KES.5,000").
    """
    if line.x0 >= value_x:
        return [line]
    label_text = value_text = None
    for i, (x0, _) in enumerate(line.runs):
        if x0 >= value_x and i > 0:
            label_text = "".join(t for _, t in line.runs[:i])
            value_text = "".join(t for _, t in line.runs[i:])
            break
    if label_text is None and (m := MERGED.match(line.text.strip())):
        label_text, value_text = m["label"], m["value"]
    if label_text is None or not label_text.strip() or not value_text.strip():
        return [line]
    label = Line(line.x0, line.y0, value_x - 1, line.y1, label_text, line.bold, line.size)
    value = Line(value_x, line.y0, line.x1, line.y1, value_text, line.bold, line.size)
    return [label, value]


def pair_rows(lines: list[Line], value_x: float) -> list[_Row]:
    """Turns one section's label and value lines into rows. See the module docstring."""
    labels = sorted((ln for ln in lines if ln.x0 < value_x), key=lambda ln: ln.y)
    values = sorted((ln for ln in lines if ln.x0 >= value_x), key=lambda ln: ln.y)

    paired: dict[int, list[Line]] = {i: [] for i in range(len(labels))}
    taken: set[int] = set()
    pending: list[Line] = []
    for v in values:
        exact = [i for i, lab in enumerate(labels) if abs(lab.y - v.y) <= SAME_LINE]
        near = [
            i for i, lab in enumerate(labels) if i not in taken and abs(lab.y - v.y) <= NEAR_LINE
        ]
        if exact:
            i = exact[0]
        elif near:
            i = min(near, key=lambda i: abs(labels[i].y - v.y))
        else:
            pending.append(v)  # continues the value above; placed after rows exist
            continue
        paired[i].append(v)
        taken.add(i)

    def mid_phrase(text: str) -> bool:
        return CONTINUES.search(text.strip()) is not None

    rows: list[_Row] = []
    carry: list[str] = []  # label lines waiting for the row below
    for i, lab in enumerate(labels):
        continues_above = bool(rows) and not carry and mid_phrase(rows[-1].label[-1])
        if continues_above:
            rows[-1].label.append(lab.text)
            rows[-1].value.extend(v.text for v in paired[i])
        elif paired[i]:
            row = _Row(label=carry + [lab.text], value=[v.text for v in paired[i]], y=lab.y)
            rows.append(row)
            carry = []
        elif rows and not carry and not mid_phrase(lab.text):
            rows[-1].label.append(lab.text)
        else:
            carry.append(lab.text)
    if carry:  # trailing label lines with no value: keep them visible as a row to review
        rows.append(_Row(label=carry, value=[], y=labels[-1].y))

    for v in pending:
        above = [r for r in rows if r.y <= v.y]
        (above[-1] if above else rows[0]).value.append(v.text)
    return rows


def extract(
    lines: list[Line],
    columns: list[PosterColumn],
    style: Style,
    exclude: list[tuple[float, float, float, float]],
) -> list[dict]:
    """Returns sections in the transcript's JSON shape, in reading order (column by column)."""

    def excluded(ln: Line) -> bool:
        return any(x0 <= ln.x0 < x1 and y0 <= ln.y < y1 for x0, y0, x1, y1 in exclude)

    def is_heading(ln: Line) -> bool:
        return (
            ln.bold
            and ln.size >= style.min_heading_size
            and ln.color in style.heading_colors
            and not ln.text.strip().startswith("Note")
        )

    out: list[dict] = []
    seen_ids: set[str] = set()
    for col in columns:
        in_col = sorted(
            (ln for ln in lines if col.x_min <= ln.x0 < col.x_max and not excluded(ln)),
            key=lambda ln: (ln.y, ln.x0),
        )
        sections: list[_Section] = []
        in_note = False
        for ln in in_col:
            text = tidy(ln.text)
            if not text:
                continue
            if is_heading(ln):
                sections.append(_Section(title=text))
                in_note = False
            elif not sections:
                continue
            elif text.startswith("Note"):
                sections[-1].notes.append(text)
                in_note = True
            elif in_note and ln.x0 < col.value_x:
                sections[-1].notes[-1] += " " + text
            else:
                in_note = False
                sections[-1].lines.extend(split_merged(ln, col.value_x))

        for s in sections:
            rows = pair_rows(s.lines, col.value_x)
            if not rows:
                continue  # a heading that only introduces the sections below it
            section_id = slug(s.title)
            n = 2
            while section_id in seen_ids:
                section_id, n = f"{slug(s.title)}-{n}", n + 1
            seen_ids.add(section_id)
            xs = [ln.x0 for ln in s.lines] + [ln.x1 for ln in s.lines]
            ys = [ln.y0 for ln in s.lines] + [ln.y1 for ln in s.lines]
            out.append(
                {
                    "id": section_id,
                    "title": s.title,
                    "page": 1,
                    "region": [
                        round(min(xs) - 2, 1),
                        round(min(ys) - 14, 1),  # include the heading above the rows
                        round(max(xs) + 2, 1),
                        round(max(ys) + 2, 1),
                    ],
                    "status": "draft",
                    "columns": ["Service", "Charge"],
                    "rows": [
                        {"cells": [tidy(" ".join(r.label)), tidy(" ".join(r.value))]} for r in rows
                    ],
                    "notes": s.notes,
                }
            )
    return out


@dataclass(frozen=True)
class Comparison:
    extracted_rows: int
    kept: int  # extracted rows found unchanged in the corrected transcript
    final_rows: int
    hand_only_sections: list[str]  # sections in the corrected transcript the extractor never saw
    changed: dict[str, list[str]]  # section id -> extracted rows that were corrected or removed
    renamed_columns: list[str]  # sections whose column headers were corrected


def compare(extracted: list[dict], final: list[dict]) -> Comparison:
    """Measures how much of the extractor's draft survived correction by a person."""
    final_by_id = {s["id"]: s for s in final}
    kept = 0
    changed: dict[str, list[str]] = {}
    renamed: list[str] = []
    for s in extracted:
        target = final_by_id.get(s["id"])
        target_rows = {tuple(r["cells"]) for r in target["rows"]} if target else set()
        if target is not None and target["columns"] != s["columns"]:
            renamed.append(s["id"])
        for r in s["rows"]:
            if tuple(r["cells"]) in target_rows:
                kept += 1
            else:
                changed.setdefault(s["id"], []).append(" | ".join(r["cells"]))
    extracted_ids = {s["id"] for s in extracted}
    return Comparison(
        extracted_rows=sum(len(s["rows"]) for s in extracted),
        kept=kept,
        final_rows=sum(len(s["rows"]) for s in final),
        hand_only_sections=[s["id"] for s in final if s["id"] not in extracted_ids],
        changed=changed,
        renamed_columns=renamed,
    )
