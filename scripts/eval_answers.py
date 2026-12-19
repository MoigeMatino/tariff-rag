"""Answers both eval sets with Claude and scores the answers. Writes reports/answer_eval.md and
reports/answer_eval.json.

Calls the Claude API once per question per configuration, so it costs money (well under $2 for
the default run) and needs credentials: an `ant auth login` profile, or ANTHROPIC_API_KEY in the
environment or .env. `--dry-run` shows how many calls a run would make and roughly how many
input tokens, without calling the API.

The answer key is a draft until the owner has checked it, and the report says so.
"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from tariff_rag.answer_eval import Scored, Summary, contains_all, evaluate, summarise
from tariff_rag.answering import EFFORT, MODEL, TOP_K, Answerer, build_context
from tariff_rag.chunking import chunk_transcript
from tariff_rag.embeddings import FastEmbedder
from tariff_rag.retrieval import FullContextRetriever, Retriever, VectorRetriever
from tariff_rag.transcript import load_transcript

ROOT = Path(__file__).resolve().parents[1]
REPORT_MD = ROOT / "reports" / "answer_eval.md"
REPORT_JSON = ROOT / "reports" / "answer_eval.json"
SETS = {
    "poster": ("Poster-worded", ROOT / "eval" / "questions.json"),
    "customer": ("Customer-worded", ROOT / "eval" / "customer_questions.json"),
}
CONFIGS = ("vector", "full-context")


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.2f}"


def summary_rows(name: str, label: str, s: Summary) -> str:
    return (
        f"| {name} | {label} | {s.n_answerable}+{s.n_fallback} | {pct(s.answer_accuracy)} | "
        f"{pct(s.citation_accuracy)} | {pct(s.false_fallback_rate)} | {pct(s.fallback_recall)} | "
        f"{pct(s.fallback_precision)} | {s.input_tokens:,} / {s.output_tokens:,} | "
        f"${s.cost_usd:.3f} | {pct(s.mean_latency_s)} |"
    )


def mark(flag: bool | None) -> str:
    return {True: "yes", False: "**no**", None: "-"}[flag]


def cell(text: str | None, limit: int = 140) -> str:
    text = (text or "").replace("|", "/").replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def detail_table(results: list[Scored]) -> list[str]:
    lines = [
        "| id | type | answer ok | cites section | fallback ok | fallback reason | answer shown |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.id} | {r.type} | {mark(r.answer_correct)} | {mark(r.citation_correct)} | "
            f"{mark(r.fallback_correct)} | {cell(r.answer.reason) or '-'} | {cell(r.answer.text)} |"
        )
    return lines


def write_reports(runs: dict, settings: dict) -> None:
    md = [
        "# Answer eval",
        "",
        f"Run {settings['run_at']}. Model {settings['model']}, effort {settings['effort']}, "
        f"top-k {settings['top_k']} for vector retrieval.",
        "",
        "**The answer key is a DRAFT** written by Claude and not yet checked by the owner. Read "
        "these numbers as provisional.",
        "",
    ]
    if settings.get("inconsistent_keys"):
        md += [
            "**Keys that fail their own check:** for these questions, the key's own "
            "`expected_answer` does not contain its `expected_values` after normalisation, "
            'usually because a value keeps the poster\'s shorthand ("p.q min"). A correct '
            "plain-English answer will be scored wrong until the owner splits those values: "
            + ", ".join(settings["inconsistent_keys"])
            + ".",
            "",
        ]
    md += [
        "Answer accuracy: answerable questions whose answer (not a fallback) contains every "
        "expected value. Citation accuracy: of the answerable questions that got an answer, the "
        "share citing the expected section. False fallback: answerable questions that got the "
        "fallback. Fallback recall and precision: on the fallback questions.",
        "",
        "| Config | Set | Questions | Answer acc. | Citation acc. | False fallback | "
        "Fallback recall | Fallback precision | Tokens in / out | Cost | Mean latency (s) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (config, set_key), results in runs.items():
        md.append(summary_rows(config, SETS[set_key][0], summarise(results)))
    for (config, set_key), results in runs.items():
        s = summarise(results)
        md += ["", f"## {config}, {SETS[set_key][0]}", ""]
        if s.false_fallback_reasons:
            md.append("False fallbacks by reason:")
            md += [f"- {reason}: {n}" for reason, n in sorted(s.false_fallback_reasons.items())]
            md.append("")
        md += detail_table(results)
    REPORT_MD.write_text("\n".join(md) + "\n")
    records = {
        "settings": settings,
        "runs": [
            {
                "config": config,
                "set": set_key,
                "summary": asdict(summarise(results)),
                "results": [asdict(r) for r in results],
            }
            for (config, set_key), results in runs.items()
        ],
    }
    REPORT_JSON.write_text(json.dumps(records, indent=2) + "\n")


def inconsistent_keys() -> list[str]:
    """Answerable questions whose own expected_answer fails the strict match on its values."""
    return [
        q["id"]
        for _, path in SETS.values()
        for q in json.loads(path.read_text())["questions"]
        if q["type"] == "answerable"
        and not contains_all(q["expected_answer"], q["expected_values"])
    ]


def load_questions(path: Path, limit: int | None) -> list[dict]:
    questions = json.loads(path.read_text())["questions"]
    return questions[:limit] if limit else questions


def build_retriever(config: str, chunks) -> Retriever:
    return (
        VectorRetriever(chunks, FastEmbedder())
        if config == "vector"
        else FullContextRetriever(chunks)
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", choices=[*CONFIGS, "all"], default="all")
    ap.add_argument("--set", choices=[*SETS, "all"], default="all", dest="set_")
    ap.add_argument("--limit", type=int, help="only the first N questions of each set")
    ap.add_argument("--effort", default=EFFORT, choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--top-k", type=int, default=TOP_K)
    ap.add_argument("--dry-run", action="store_true", help="count calls and tokens, call nothing")
    args = ap.parse_args()

    configs = CONFIGS if args.config == "all" else (args.config,)
    set_keys = tuple(SETS) if args.set_ == "all" else (args.set_,)
    chunks = chunk_transcript(load_transcript())
    source = json.loads((ROOT / "data" / "source.json").read_text())

    if args.dry_run:
        calls, chars = 0, 0
        for config in configs:
            retriever = build_retriever(config, chunks)
            for set_key in set_keys:
                for q in load_questions(SETS[set_key][1], args.limit):
                    hits = retriever.search(q["question"], k=args.top_k)
                    calls += 1
                    chars += len(build_context([h.chunk for h in hits])) + 1500  # + prompt
        est_tokens = chars // 4
        print(
            f"{calls} API calls, about {est_tokens:,} input tokens "
            f"(about ${est_tokens * 4 / 1e6:.2f} of input at $4 per million), plus output."
        )
        return 0

    load_dotenv(ROOT / ".env")  # sets ANTHROPIC_API_KEY if .env has it; never printed
    client = anthropic.Anthropic()
    runs = {}
    try:
        for config in configs:
            answerer = Answerer(
                build_retriever(config, chunks),
                client,
                edition=source["edition"],
                effort=args.effort,
                top_k=args.top_k if config == "vector" else len(chunks),
            )
            for set_key in set_keys:
                questions = load_questions(SETS[set_key][1], args.limit)
                print(f"{config} / {set_key}: {len(questions)} questions…", flush=True)
                runs[(config, set_key)] = evaluate(answerer, questions)
    except anthropic.AuthenticationError:
        print("No valid credentials. Run `ant auth login`, or set ANTHROPIC_API_KEY in .env.")
        return 1
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
        print(f"The API call failed ({type(e).__name__}); no report written. {e}")
        return 1

    settings = {
        "run_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "model": MODEL,
        "effort": args.effort,
        "top_k": args.top_k,
        "limit": args.limit,
        "edition": source["edition"],
        "inconsistent_keys": inconsistent_keys(),
    }
    write_reports(runs, settings)
    print(REPORT_MD.read_text().split("\n## ")[0])
    print(f"Wrote {REPORT_MD.relative_to(ROOT)} and {REPORT_JSON.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
