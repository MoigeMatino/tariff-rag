"""Tests for the position-based extractor, on small made-up layouts that copy cases from the
NCBA poster. Coordinates are PDF points; rows sit about 11 points apart, as on the poster."""

from tariff_rag.extraction import (
    Line,
    PosterColumn,
    Style,
    compare,
    extract,
    pair_rows,
    split_merged,
)

VALUE_X = 220
BLUE = 0x39B3E2
COLUMN = [PosterColumn(x_min=0, x_max=395, value_x=VALUE_X)]
STYLE = Style(heading_colors=(BLUE,))


def label(y, text):
    return Line(47, y, 200, y + 11, text)


def value(y, text, x=257):
    return Line(x, y, x + 80, y + 11, text)


def heading(y, text):
    return Line(47, y, 200, y + 11, text, bold=True, size=8.7, color=BLUE)


def rows(lines):
    return [(" ".join(r.label), " ".join(r.value)) for r in pair_rows(lines, VALUE_X)]


def test_label_and_value_on_one_baseline_pair_up():
    lines = [label(89, "Manual Bankers Draft (FCY)"), value(89, "USD 10")]
    assert rows(lines) == [("Manual Bankers Draft (FCY)", "USD 10")]


def test_a_wrapped_value_continues_the_row_above():
    lines = [
        label(611, "FCY cheques unpaid (Off shore)"),
        value(611, "USD 25 + other"),
        value(622, "bank charges"),
        label(633, "Incoming Cheque Collection"),
        value(633, "0.4% min KES. 2,000"),
    ]
    assert rows(lines) == [
        ("FCY cheques unpaid (Off shore)", "USD 25 + other bank charges"),
        ("Incoming Cheque Collection", "0.4% min KES. 2,000"),
    ]


def test_values_printed_a_few_points_out_of_line_still_pair():
    # Gold Credit Cards: the values sit about 4 points above their labels.
    lines = [
        label(1223, "Annual fee - Unsecured Cards"),
        label(1234, "Annual fee - Secured Cards"),
        value(1219, "KES. 4,500 or USD 100"),
        value(1230, "KES. 2,500 0r USD 30"),
    ]
    assert rows(lines) == [
        ("Annual fee - Unsecured Cards", "KES. 4,500 or USD 100"),
        ("Annual fee - Secured Cards", "KES. 2,500 0r USD 30"),
    ]


def test_a_label_ending_mid_phrase_absorbs_the_next_line_and_its_value():
    lines = [
        label(698, "Outward FCY cheques negotiated and"),
        value(698, "KES. 1 ,750 or USD 25 if"),
        label(709, "returned unpaid by correspondents"),
        value(709, "payable in FCY + other"),
    ]
    assert rows(lines) == [
        (
            "Outward FCY cheques negotiated and returned unpaid by correspondents",
            "KES. 1 ,750 or USD 25 if payable in FCY + other",
        )
    ]


def test_a_label_line_ending_mid_phrase_starts_the_row_below():
    lines = [
        label(116, "Amendment Guarantees"),
        value(116, "0.5% p.q Min KES 2,500"),
        label(128, "Guarantee amendment not"),
        label(139, "involving increase in value or tenor"),
        value(139, "KES. 2,500"),
    ]
    assert rows(lines)[1] == (
        "Guarantee amendment not involving increase in value or tenor",
        "KES. 2,500",
    )


def test_a_label_line_with_no_value_otherwise_continues_the_row_above():
    lines = [
        label(1302, "Minimum Operating Balance/ Minimum Interest Earning"),
        value(1302, "Nil"),
        label(1313, "Balance/ Account opening Balance/ Ledger Fees"),
        label(1324, "Per Transaction Fees"),
        value(1324, "Nil"),
    ]
    assert rows(lines) == [
        (
            "Minimum Operating Balance/ Minimum Interest Earning "
            "Balance/ Account opening Balance/ Ledger Fees",
            "Nil",
        ),
        ("Per Transaction Fees", "Nil"),
    ]


def test_a_line_holding_label_and_value_is_split_by_wide_space():
    line = Line(724, 368, 960, 379, "Foreign Postage          KES.5,000")
    label_line, value_line = split_merged(line, 870)
    assert (label_line.text, value_line.text) == ("Foreign Postage", "KES.5,000")
    assert value_line.x0 >= 870


def test_a_line_holding_label_and_value_is_split_by_text_runs():
    runs = (
        (47, "Visa Spend Clarity(Corporate card  Spend Service)"),
        (251, " "),
        (257, "KES. 3,500"),
    )
    line = Line(47, 1083, 382, 1094, "".join(t for _, t in runs), runs=runs)
    label_line, value_line = split_merged(line, VALUE_X)
    assert label_line.text.strip() == "Visa Spend Clarity(Corporate card  Spend Service)"
    assert value_line.text.strip() == "KES. 3,500"


def test_headings_start_sections_and_headings_without_rows_are_dropped():
    lines = [
        Line(47, 64, 120, 76, "CASH GENERAL", bold=True, size=10, color=BLUE),
        heading(79, "Bankers Cheques & Drafts"),
        label(89, "Replacement"),
        value(89, "KES. 1,500"),
        heading(169, "Boarderless Banking"),
        label(180, "Cash withdrawal"),
        value(180, "0.5% max USD 50"),
    ]
    sections = extract(lines, COLUMN, STYLE, exclude=[])
    assert [s["id"] for s in sections] == ["bankers-cheques-drafts", "boarderless-banking"]
    assert sections[0]["rows"] == [{"cells": ["Replacement", "KES. 1,500"]}]
    assert sections[0]["status"] == "draft"


def test_notes_and_their_continuation_lines_become_section_notes():
    lines = [
        heading(222, "Documentary Collections (Imports)"),
        label(234, "Holding charges"),
        value(234, "KES. 2,500 p.m"),
        Line(
            47, 321, 300, 332, "Note: if bills not honored on due date then", bold=True, color=BLUE
        ),
        label(332, "charged monthly until time of payment."),
    ]
    (section,) = extract(lines, COLUMN, STYLE, exclude=[])
    assert section["rows"] == [{"cells": ["Holding charges", "KES. 2,500 p.m"]}]
    assert section["notes"] == [
        "Note: if bills not honored on due date then charged monthly until time of payment."
    ]


def test_excluded_regions_are_left_out():
    lines = [heading(79, "Kept"), label(89, "A"), value(89, "KES. 1"), label(500, "Grid cell")]
    (section,) = extract(lines, COLUMN, STYLE, exclude=[(0, 400, 395, 600)])
    assert section["rows"] == [{"cells": ["A", "KES. 1"]}]


def test_compare_counts_kept_corrected_and_hand_made_rows():
    extracted = [
        {
            "id": "a",
            "columns": ["Service", "Charge"],
            "rows": [{"cells": ["x", "1"]}, {"cells": ["y", "2"]}],
        }
    ]
    final = [
        {
            "id": "a",
            "columns": ["Item", "Charge"],
            "rows": [{"cells": ["x", "1"]}, {"cells": ["y", "3"]}],
        },
        {"id": "grid", "columns": ["Account"], "rows": [{"cells": ["Gold"]}]},
    ]
    c = compare(extracted, final)
    assert (c.extracted_rows, c.kept, c.final_rows) == (2, 1, 3)
    assert c.changed == {"a": ["y | 2"]}
    assert c.renamed_columns == ["a"]
    assert c.hand_only_sections == ["grid"]
