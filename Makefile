.PHONY: install setup lint test verify-source inspect extract extraction-report crosscheck eval-retrieval ask eval-answers index serve smoke video check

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

# The demo video, GIF and poster into docs/demo/. Serves web/ on :8767 for the recording.
# Needs Node 20.10+, google-chrome and ffmpeg (nothing from npm).
video:
	cd web && python3 -m http.server 8767 >/dev/null 2>&1 & pid=$$!; sleep 1; \
	node --experimental-websocket scripts/record-video.mjs $(or $(URL),http://localhost:8767/?demo) docs/demo; \
	status=$$?; kill $$pid; exit $$status

check: lint test
