"""Tests for the HTTP API, with a fake Claude client and BM25 retrieval: no API calls, no model
download."""

import json
import logging
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from tariff_rag.answering import Answerer
from tariff_rag.api import (
    ROOT,
    RateLimiter,
    Settings,
    SpendGuard,
    create_app,
    has_claude_credentials,
    make_claude_client,
    mask_numbers,
)
from tariff_rag.chunking import chunk_transcript
from tariff_rag.retrieval import BM25Retriever
from tariff_rag.transcript import load_transcript

CHUNKS = chunk_transcript(load_transcript())
LOCKER = "safe-deposit-locker-01"
GOOD = {"covered": True, "answer": "A large locker is KES. 5,500 a year.", "citations": [LOCKER]}


class FakeClaude:
    """Returns one canned reply, or raises the error it was given."""

    def __init__(self, reply=GOOD, error=None, input_tokens=2000, output_tokens=100):
        self.reply, self.error, self.calls = reply, error, 0
        self.usage = SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return SimpleNamespace(
            model="claude-opus-5-5",
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=json.dumps(self.reply))],
            usage=self.usage,
        )


def make_client(claude=None, settings=None, **kwargs):
    claude = claude or FakeClaude()
    answerer = Answerer(BM25Retriever(CHUNKS), claude, edition="NCBA TARIFF/05/26")
    app = create_app(answerer, CHUNKS, "NCBA TARIFF/05/26", settings or Settings(), **kwargs)
    return TestClient(app), claude


def api_error(cls, status):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("error", response=httpx.Response(status, request=request), body=None)


def test_health_reports_what_is_loaded_without_calling_claude():
    client, claude = make_client()
    body = client.get("/health").json()
    assert body == {
        "status": "ok",
        "edition": "NCBA TARIFF/05/26",
        "chunks": len(CHUNKS),
        "model": "claude-opus-5-5",
        "retriever": "bm25",
        "claude_key": True,
        "hosted": False,
    }
    assert claude.calls == 0


def test_ask_returns_the_checked_answer_with_citations():
    client, _ = make_client()
    r = client.post("/ask", json={"question": "Annual rental for a large safe deposit locker?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "A large locker is KES. 5,500 a year."
    assert body["fallback"] is False and body["fallback_kind"] is None
    assert body["citations"] == [
        {
            "chunk_id": LOCKER,
            "section_id": "safe-deposit-locker",
            "label": "Page 1, Safe Deposit Locker",
        }
    ]
    assert r.headers["X-Request-ID"] == body["request_id"]


def test_ask_returns_the_fallback_with_its_kind_and_no_internal_detail():
    reply = {"covered": False, "answer": "Not in the excerpts.", "citations": []}
    client, _ = make_client(FakeClaude(reply))
    body = client.post("/ask", json={"question": "Personal loan fee?"}).json()
    assert body["fallback"] is True and body["fallback_kind"] == "not_covered"
    assert body["answer"] == "The tariff guide does not cover this."
    assert "reason" not in body and "Not in the excerpts" not in json.dumps(body)


@pytest.mark.parametrize("question", ["", "   ", "x" * 501])
def test_blank_or_overlong_questions_are_rejected_before_any_call(question):
    client, claude = make_client()
    assert client.post("/ask", json={"question": question}).status_code == 422
    assert claude.calls == 0


def test_a_chunk_can_be_fetched_by_id_and_an_unknown_id_is_404():
    client, _ = make_client()
    body = client.get(f"/chunks/{LOCKER}").json()
    assert body["section_title"] == "Safe Deposit Locker"
    assert body["citation"] == "Page 1, Safe Deposit Locker"
    assert "5,500" in body["text"] and len(body["region"]) == 4
    assert client.get("/chunks/no-such-chunk").status_code == 404


@pytest.mark.parametrize(
    "error, retry_after",
    [
        (api_error(anthropic.AuthenticationError, 401), None),
        (api_error(anthropic.RateLimitError, 429), "30"),
        (api_error(anthropic.InternalServerError, 500), None),
        (anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")), None),
        # What the SDK raises when no credentials are set up (found by running the real server).
        (TypeError("Could not resolve authentication method."), None),
    ],
)
def test_claude_errors_become_a_plain_503(error, retry_after):
    client, _ = make_client(FakeClaude(error=error))
    r = client.post("/ask", json={"question": "Locker rental?"})
    assert r.status_code == 503
    assert r.json() == {"detail": "The answering service is unavailable. Please try again later."}
    assert r.headers.get("Retry-After") == retry_after


def test_the_rate_limit_stops_a_client_after_the_limit_and_frees_up_after_a_minute():
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])
    client, claude = make_client(rate_limiter=limiter)
    ask = lambda: client.post("/ask", json={"question": "Locker rental?"})  # noqa: E731
    assert [ask().status_code for _ in range(3)] == [200, 200, 429]
    assert claude.calls == 2
    now[0] = 61.0
    assert ask().status_code == 200


def test_the_rate_limit_does_not_apply_to_health_or_chunks():
    client, _ = make_client(rate_limiter=RateLimiter(1))
    for _ in range(5):
        assert client.get("/health").status_code == 200
        assert client.get(f"/chunks/{LOCKER}").status_code == 200


def test_the_spending_cap_stops_calls_once_reached_and_resets_the_next_day():
    day = ["2026-12-19"]
    guard = SpendGuard(0.01, today=lambda: day[0])
    # Each call: 2,000 in at $4/M + 100 out at $20/M = $0.010, which reaches the cap.
    client, claude = make_client(spend_guard=guard)
    ask = lambda: client.post("/ask", json={"question": "Locker rental?"})  # noqa: E731
    assert ask().status_code == 200
    assert guard.spent_today == pytest.approx(0.010)
    assert ask().status_code == 503 and claude.calls == 1
    day[0] = "2026-12-20"
    assert ask().status_code == 200


def test_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("TARIFF_RATE_LIMIT_PER_MINUTE", "3")
    monkeypatch.setenv("TARIFF_DAILY_BUDGET_USD", "0.5")
    assert Settings.from_env() == Settings(requests_per_minute=3, daily_budget_usd=0.5)
    monkeypatch.setenv("TARIFF_BEHIND_PROXY", "1")
    assert Settings.from_env().behind_proxy is True


def test_each_ask_logs_one_json_line_with_numbers_masked(caplog):
    client, _ = make_client()
    with caplog.at_level(logging.INFO, logger="tariff_rag.api"):
        client.post("/ask", json={"question": "Locker fee for account 0123456789?"})
    (record,) = [json.loads(r.message) for r in caplog.records if r.name == "tariff_rag.api"]
    assert record["question"] == "Locker fee for account [number]?"
    assert record["status"] == 200 and record["fallback"] is False
    assert record["input_tokens"] == 2000 and record["cost_usd"] == pytest.approx(0.01)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("call 0712 345 678", "call [number]"),
        ("card 4111-1111-1111-1111", "card [number]"),
        ("withdraw Kshs 100,000", "withdraw Kshs 100,000"),
        ("withdraw 50000", "withdraw 50000"),
    ],
)
def test_mask_numbers_hides_long_digit_runs_but_keeps_fees(text, expected):
    assert mask_numbers(text) == expected


# The web page (milestone 4) is served from web/ by the same app.


def test_root_serves_the_web_page_with_security_headers():
    client, claude = make_client()
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "Tariff guide assistant" in r.text
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert claude.calls == 0


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("/app.js", "javascript"),
        ("/style.css", "text/css"),
        ("/fonts/figtree-latin-wght.woff2", "font/woff2"),  # served here: the page loads no CDN
    ],
)
def test_page_assets_are_served(path, kind):
    client, _ = make_client()
    r = client.get(path)
    assert r.status_code == 200
    assert kind in r.headers["content-type"]


def test_api_routes_still_answer_alongside_the_page():
    client, _ = make_client()
    assert client.get("/health").json()["status"] == "ok"
    assert client.get(f"/chunks/{LOCKER}").status_code == 200
    r = client.post("/ask", json={"question": "Annual rental for a large safe deposit locker?"})
    assert r.status_code == 200 and r.json()["fallback"] is False
    assert "content-security-policy" in r.headers


def test_unknown_paths_are_404_not_the_page():
    client, _ = make_client()
    assert client.get("/no-such-file.js").status_code == 404
    assert client.get("/chunks/no-such-chunk").status_code == 404


def test_api_docs_keep_working_without_the_page_policy():
    # /docs loads Swagger UI from a CDN, which the page's policy would block.
    client, _ = make_client()
    r = client.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers


def test_app_runs_without_a_web_folder(tmp_path):
    claude = FakeClaude()
    answerer = Answerer(BM25Retriever(CHUNKS), claude, edition="NCBA TARIFF/05/26")
    app = create_app(answerer, CHUNKS, "NCBA TARIFF/05/26", web_dir=tmp_path / "missing")
    client = TestClient(app)
    assert client.get("/").status_code == 404
    assert client.get("/health").status_code == 200


def test_page_never_writes_server_text_as_html():
    # Answers and chunk text come from the model and the guide; they must go in as plain text.
    from tariff_rag.api import WEB_DIR

    script = (WEB_DIR / "app.js").read_text()
    for sink in (".innerHTML", ".outerHTML", ".insertAdjacentHTML", "document.write"):
        assert sink not in script, sink


# Behind Render's proxy the rate limit counts the address the proxy appends, not one the client
# wrote itself (build log 05).


def ask_from(client, forwarded=None):
    headers = {"X-Forwarded-For": forwarded} if forwarded else {}
    q = {"question": "Annual rental for a large safe deposit locker?"}
    return client.post("/ask", json=q, headers=headers).status_code


def test_behind_a_proxy_the_last_forwarded_address_is_the_client():
    client, _ = make_client(settings=Settings(requests_per_minute=1, behind_proxy=True))
    assert ask_from(client, "41.90.1.1") == 200
    assert ask_from(client, "41.90.1.1") == 429
    assert ask_from(client, "41.90.2.2") == 200  # another client gets its own allowance


def test_a_client_cannot_dodge_the_limit_by_writing_its_own_forwarded_address():
    client, _ = make_client(settings=Settings(requests_per_minute=1, behind_proxy=True))
    assert ask_from(client, "41.90.1.1") == 200
    assert ask_from(client, "9.9.9.9, 41.90.1.1") == 429  # the made-up first entry is ignored
    assert ask_from(client, "8.8.8.8,41.90.1.1") == 429


def test_without_a_proxy_forwarded_headers_are_ignored():
    client, _ = make_client(settings=Settings(requests_per_minute=1))
    assert ask_from(client, "41.90.1.1") == 200
    assert ask_from(client, "41.90.2.2") == 429  # same TestClient address either way


def test_page_says_it_is_independent_of_the_bank():
    # The page uses NCBA's colours (DECISIONS 014), so it must say near the top, not only in the
    # footer, that it is not an NCBA service.
    client, _ = make_client()
    page = client.get("/").text
    notice = page.index("not affiliated with NCBA")
    assert notice < page.index("<main")
    assert "ncba" not in page.lower().split("<title>")[1].split("</title>")[0]


@pytest.mark.parametrize("path", ["/", "/app.js", "/style.css"])
def test_page_files_are_revalidated_on_every_load(path):
    # Otherwise a browser can mix a new page with old cached styles and script after a deploy.
    client, _ = make_client()
    first = client.get(path)
    assert first.headers["cache-control"] == "no-cache"
    again = client.get(path, headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304  # unchanged files cost almost nothing to recheck


def test_how_it_works_links_go_somewhere_real():
    # Each card ends in a link: to the question box, the guide's official copy, and the write-up.
    client, _ = make_client()
    page = client.get("/").text
    source = json.loads((ROOT / "data" / "source.json").read_text())
    assert 'class="how-link" href="#question"' in page
    assert 'id="question"' in page
    assert f'href="{source["download_url"]}"' in page
    assert "docs/explainer.md" in page


# Bring your own key: a local copy run before `make setup` has no Claude credential.


def test_without_a_key_health_says_so_and_ask_explains_how_to_fix_it(caplog):
    client, claude = make_client(claude_key=False)
    assert client.get("/health").json()["claude_key"] is False
    with caplog.at_level(logging.INFO, logger="tariff_rag.api"):
        r = client.post("/ask", json={"question": "How much is a large locker?"})
    assert r.status_code == 503
    assert r.json()["code"] == "no_api_key"
    assert "make setup" in r.json()["detail"]
    assert claude.calls == 0  # nothing is sent, nothing is spent
    assert "no api key" in caplog.text


def test_blank_questions_are_still_rejected_first_without_a_key():
    client, _ = make_client(claude_key=False)
    assert client.post("/ask", json={"question": "  "}).status_code == 422


@pytest.mark.parametrize(
    ("attributes", "expected"),
    [
        ({"api_key": "sk-ant-x", "auth_token": None, "credentials": None}, True),
        ({"api_key": None, "auth_token": "token", "credentials": None}, True),
        ({"api_key": None, "auth_token": None, "credentials": object()}, True),  # ant auth login
        ({"api_key": None, "auth_token": None, "credentials": None}, False),
    ],
)
def test_credential_detection_looks_only_at_presence(attributes, expected):
    assert has_claude_credentials(SimpleNamespace(**attributes)) is expected


def test_a_real_client_with_and_without_a_key_is_detected(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    assert make_claude_client(lambda **kw: anthropic.Anthropic(api_key="sk-ant-test"))[1] is True
    no_key = SimpleNamespace(api_key=None, auth_token=None, credentials=None)
    assert make_claude_client(lambda **kw: no_key) == (no_key, False)


def test_an_unloadable_ant_profile_means_no_key_not_a_crash(monkeypatch, tmp_path):
    # Pointing the SDK at a config folder with no profile makes the client raise on creation.
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    client, has_key = make_claude_client()
    assert has_key is False
    assert isinstance(client, anthropic.Anthropic)


def test_page_has_the_bring_your_own_key_panel_hidden_by_default():
    client, _ = make_client()
    page = client.get("/").text
    assert '<aside id="byok" class="byok" aria-labelledby="byok-title" hidden>' in page
    assert "make setup" in page


def test_hosted_without_a_key_does_not_tell_visitors_to_run_make_setup():
    client, claude = make_client(settings=Settings(behind_proxy=True), claude_key=False)
    health = client.get("/health").json()
    assert health["hosted"] is True and health["claude_key"] is False
    r = client.post("/ask", json={"question": "How much is a large locker?"})
    assert r.status_code == 503 and r.json()["code"] == "no_api_key"
    assert "make setup" not in r.json()["detail"]
    assert claude.calls == 0
