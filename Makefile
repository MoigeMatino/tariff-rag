.PHONY: install setup lint test verify-source inspect extract extraction-report crosscheck eval-retrieval ask eval-answers index serve smoke check

install:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest -q

verify-source:
	uv run python scripts/verify_source.py

inspect: verify-source
	uv run python scripts/inspect_pdf.py

extract: verify-source
	uv run python scripts/extract_transcript.py

extraction-report:
	uv run python scripts/extraction_report.py

crosscheck: verify-source
	uv run python scripts/crosscheck_transcript.py

eval-retrieval:
	uv run python scripts/eval_retrieval.py

eval-answers:
	uv run python scripts/eval_answers.py $(ARGS)

index:
	uv run python scripts/build_index.py

# Bring your own key: asks for a Claude API key (hidden), checks it, saves it in .env.
# ARGS=--check checks the saved key without changing anything.
setup:
	uv run python scripts/setup.py $(ARGS)

serve:
	uv run uvicorn --factory tariff_rag.api:create_default_app --port 8000

smoke:
	uv run python scripts/smoke.py "$(URL)" $(ARGS)

ask:
	uv run python scripts/ask.py "$(Q)"

check: lint test
