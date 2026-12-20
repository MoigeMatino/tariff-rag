"""HTTP API over the answering pipeline.

Endpoints:
- POST /ask           answers a question, with citations or the fallback;
- GET  /chunks/{id}   the source text behind a citation;
- GET  /health        what is loaded; never calls Claude;
- GET  /              the web page in `web/`, which calls the three endpoints above.

`create_app` takes its parts (answerer, chunks, settings), so tests can pass a fake Claude client
and a keyword retriever. `create_default_app` builds the real parts once, at startup:
`uvicorn --factory tariff_rag.api:create_default_app`.

Two guards protect the Claude bill: a per-client request limit on /ask, and a daily spending cap.
Both live in memory, which is enough for one instance; a restart resets them.
"""

import json
import logging
import os
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import anthropic
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from tariff_rag.answering import Answer, Answerer, cost_usd
from tariff_rag.chunking import Chunk

ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT / "web"
MAX_QUESTION_CHARS = 500
log = logging.getLogger("tariff_rag.api")


@dataclass(frozen=True)
class Settings:
    requests_per_minute: int = 10  # per client, on /ask only
    daily_budget_usd: float = 2.00  # estimated Claude spend per UTC day, across all clients
    behind_proxy: bool = False  # take the client address from X-Forwarded-For (see client_ip)

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            requests_per_minute=int(os.environ.get("TARIFF_RATE_LIMIT_PER_MINUTE", 10)),
            daily_budget_usd=float(os.environ.get("TARIFF_DAILY_BUDGET_USD", 2.00)),
            behind_proxy=os.environ.get("TARIFF_BEHIND_PROXY", "") == "1",
        )


def client_ip(request: Request, behind_proxy: bool) -> str:
    """The address the rate limit counts requests against.

    Behind a proxy such as Render's, every request arrives from the proxy, so the client's own
    address has to come from X-Forwarded-For. Only the last entry is used: the proxy appends the
    address it saw, while anything before it was sent by the client and can be made up. (Trusting
    the first entry let a client pick a fresh address for every request: build log 05.)
    """
    if behind_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        last = forwarded.rsplit(",", 1)[-1].strip()
        if last:
            return last
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """At most `limit` requests per client in any 60-second window."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.clock = clock
        self._seen: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, client: str) -> int | None:
        """Records the request and returns None if allowed, else seconds until a slot frees."""
        now = self.clock()
        with self._lock:
            times = self._seen[client]
            while times and now - times[0] >= 60:
                times.popleft()
            if len(times) >= self.limit:
                return max(1, int(60 - (now - times[0])) + 1)
            times.append(now)
            return None


class SpendGuard:
    """Stops new Claude calls once the day's estimated spend reaches the budget.

    Cost is known only after a call, so the last call of a day can take spend slightly past the
    budget, by at most one request's cost.
    """

    def __init__(self, budget_usd: float, today: Callable[[], str] | None = None):
        self.budget_usd = budget_usd
        self.today = today or (lambda: datetime.now(UTC).date().isoformat())
        self._day = self.today()
        self._spent = 0.0
        self._lock = threading.Lock()

    def _roll(self) -> None:
        if (day := self.today()) != self._day:
            self._day, self._spent = day, 0.0

    def allows_call(self) -> bool:
        with self._lock:
            self._roll()
            return self._spent < self.budget_usd

    def add(self, usd: float) -> None:
        with self._lock:
            self._roll()
            self._spent += usd

    @property
    def spent_today(self) -> float:
        with self._lock:
            self._roll()
            return self._spent


_LONG_NUMBER = re.compile(r"\d(?:[\s-]?\d){5,}")


def mask_numbers(text: str) -> str:
    """Hides runs of six or more digits (account, card or phone numbers) before logging.

    Fees written with separators ("100,000") are kept; a bare "1000000" is masked too.
    """
    return _LONG_NUMBER.sub("[number]", text)


class AskRequest(BaseModel):
    question: str = Field(max_length=MAX_QUESTION_CHARS)

    @field_validator("question")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("question must not be blank")
        return v


class CitationOut(BaseModel):
    chunk_id: str
    section_id: str
    label: str


class AskResponse(BaseModel):
    request_id: str
    answer: str
    fallback: bool
    fallback_kind: str | None  # not_covered, declined or unverified; null when answered
    citations: list[CitationOut]


class ChunkOut(BaseModel):
    id: str
    section_id: str
    section_title: str
    page: int
    region: tuple[float, float, float, float]  # x0, y0, x1, y1 on the page, in PDF points
    citation: str
    text: str


class HealthOut(BaseModel):
    status: str
    edition: str
    chunks: int
    model: str
    retriever: str
    claude_key: bool  # whether a Claude credential is set up; never the credential itself
    hosted: bool  # behind a hosting proxy (Render), not a local copy


def has_claude_credentials(client) -> bool:
    """Whether the Anthropic client found a credential: an API key, a token or an
    `ant auth login` profile. Looks only at whether one is present, never at its value."""
    return any(getattr(client, name, None) for name in ("api_key", "auth_token", "credentials"))


def make_claude_client(
    factory: Callable[..., anthropic.Anthropic] = anthropic.Anthropic,
) -> tuple[anthropic.Anthropic, bool]:
    """The Claude client, and whether it has a credential to call with.

    The SDK raises CredentialsError on construction when it is pointed at an `ant` profile it
    cannot load (a missing or broken config file). That is the same situation for a user as
    having no key, so the app starts anyway and the page shows the bring-your-own-key steps.
    The placeholder client is never called: /ask refuses without a credential.
    """
    try:
        client = factory()
    except anthropic.CredentialsError as e:
        log.warning("Claude credentials could not be loaded (%s)", type(e).__name__)
        return factory(api_key="no-key-configured"), False
    return client, has_claude_credentials(client)


HOSTED_NO_KEY_DETAIL = "The answering service isn't set up yet. Please try again later."
NO_KEY_DETAIL = (
    "No Claude API key is set up for this copy of the assistant. Bring your own key: run "
    "`make setup` in the project folder, then restart `make serve`."
)


def unavailable(request_id: str, retry_after: int | None = None) -> JSONResponse:
    headers = {"X-Request-ID": request_id}
    if retry_after:
        headers["Retry-After"] = str(retry_after)
    return JSONResponse(
        {"detail": "The answering service is unavailable. Please try again later."},
        status_code=503,
        headers=headers,
    )


def log_ask(request_id: str, question: str, started: float, status: int, **fields) -> None:
    record = {
        "event": "ask",
        "request_id": request_id,
        "status": status,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "question": mask_numbers(question),
        **fields,
    }
    log.info(json.dumps(record))


def answer_fields(answer: Answer) -> dict:
    return {
        "fallback": answer.fallback,
        "fallback_kind": answer.fallback_kind,
        "reason": answer.reason,
        "model": answer.model,
        "input_tokens": answer.input_tokens,
        "output_tokens": answer.output_tokens,
        "cost_usd": round(cost_usd(answer), 5),
        "retrieved": answer.retrieved,
        "model_text": answer.model_text if answer.fallback else None,
    }


# Sent with every response except FastAPI's /docs pages, which load their scripts from a CDN.
# The page runs only its own script and styles, connects only to this server, and cannot be framed.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
DOCS_PATHS = ("/docs", "/redoc")


def create_app(
    answerer: Answerer,
    chunks: Sequence[Chunk],
    edition: str,
    settings: Settings | None = None,
    rate_limiter: RateLimiter | None = None,
    spend_guard: SpendGuard | None = None,
    web_dir: Path | None = WEB_DIR,
    claude_key: bool = True,
) -> FastAPI:
    settings = settings or Settings()
    limiter = rate_limiter or RateLimiter(settings.requests_per_minute)
    spend = spend_guard or SpendGuard(settings.daily_budget_usd)
    by_id = {c.id: c for c in chunks}

    app = FastAPI(
        title="tariff-rag",
        description="Answers questions about NCBA Bank Kenya's tariff guide, with citations.",
        version="0.4.0",
    )
    app.state.spend = spend

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        if not request.url.path.startswith(DOCS_PATHS):
            response.headers.update(SECURITY_HEADERS)
        # The page and its files must be checked for a newer version on every load (an unchanged
        # file costs a 304). Without this, browsers guess a lifetime from Last-Modified and can
        # pair a new index.html with yesterday's style.css and app.js after a deploy.
        response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.get("/health", response_model=HealthOut)
    def health() -> HealthOut:
        return HealthOut(
            status="ok",
            edition=edition,
            chunks=len(by_id),
            model=answerer.model,
            retriever=answerer.retriever.name,
            claude_key=claude_key,
            hosted=settings.behind_proxy,
        )

    @app.get("/chunks/{chunk_id}", response_model=ChunkOut)
    def get_chunk(chunk_id: str) -> ChunkOut:
        chunk = by_id.get(chunk_id)
        if chunk is None:
            raise HTTPException(status_code=404, detail="No chunk with that id.")
        return ChunkOut(
            id=chunk.id,
            section_id=chunk.section_id,
            section_title=chunk.section_title,
            page=chunk.page,
            region=chunk.region,
            citation=chunk.citation(),
            text=chunk.text,
        )

    @app.post(
        "/ask",
        response_model=AskResponse,
        responses={429: {"description": "Too many requests"}, 503: {"description": "Unavailable"}},
    )
    def ask(body: AskRequest, request: Request, response: Response):
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response.headers["X-Request-ID"] = request_id
        client = client_ip(request, settings.behind_proxy)

        if (wait := limiter.check(client)) is not None:
            log_ask(request_id, body.question, started, 429)
            return JSONResponse(
                {"detail": "Too many questions. Please wait a minute and try again."},
                status_code=429,
                headers={"Retry-After": str(wait), "X-Request-ID": request_id},
            )
        if not claude_key:
            # Someone running it locally before `make setup`: say how to fix it, spend nothing.
            log_ask(request_id, body.question, started, 503, error="no api key")
            return JSONResponse(
                {
                    # A visitor to the hosted site can't run `make setup`; only the owner can fix
                    # it, and the startup log and `make smoke` tell them.
                    "detail": HOSTED_NO_KEY_DETAIL if settings.behind_proxy else NO_KEY_DETAIL,
                    "code": "no_api_key",
                },
                status_code=503,
                headers={"X-Request-ID": request_id},
            )
        if not spend.allows_call():
            log_ask(request_id, body.question, started, 503, error="daily budget reached")
            return unavailable(request_id)

        try:
            answer = answerer.answer(body.question)
        except anthropic.RateLimitError:
            log_ask(request_id, body.question, started, 503, error="claude rate limit")
            return unavailable(request_id, retry_after=30)
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            # Authentication, permission, bad request, server and network errors alike: the
            # caller cannot fix any of them, and the details stay in the log.
            log_ask(request_id, body.question, started, 503, error=type(e).__name__)
            return unavailable(request_id)
        except Exception as e:
            # Anything else, such as the TypeError the SDK raises when no credentials are set
            # up. The caller gets the same 503; the traceback goes to the log, not the response.
            log.exception("unexpected error answering %s", request_id)
            log_ask(request_id, body.question, started, 503, error=type(e).__name__)
            return unavailable(request_id)

        spend.add(cost_usd(answer))
        log_ask(request_id, body.question, started, 200, **answer_fields(answer))
        return AskResponse(
            request_id=request_id,
            answer=answer.text,
            fallback=answer.fallback,
            fallback_kind=answer.fallback_kind,
            citations=[CitationOut(**vars(c)) for c in answer.citations],
        )

    # Mounted last, so the API routes above match first; html=True serves index.html at "/".
    if web_dir is not None and web_dir.is_dir():
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")

    return app


def create_default_app() -> FastAPI:
    """The real app: vector retrieval, the Claude client, settings from the environment."""
    from dotenv import load_dotenv

    from tariff_rag.chunking import chunk_transcript
    from tariff_rag.embeddings import FastEmbedder
    from tariff_rag.index import index_exists, load_index
    from tariff_rag.retrieval import VectorRetriever
    from tariff_rag.transcript import load_transcript

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    load_dotenv(ROOT / ".env")  # sets ANTHROPIC_API_KEY if .env has it; never logged
    source = json.loads((ROOT / "data" / "source.json").read_text())
    chunks = chunk_transcript(load_transcript())
    embedder = FastEmbedder()
    if index_exists():
        # Built by `make index` or the Docker build. A stale index stops startup (StaleIndexError):
        # serving old vectors would quietly send the wrong chunks to Claude.
        retriever = VectorRetriever(chunks, embedder, load_index(chunks, embedder.name))
        log.info("loaded the precomputed index")
    else:
        log.info("no precomputed index; embedding %d chunks at startup", len(chunks))
        retriever = VectorRetriever(chunks, embedder)
    client, claude_key = make_claude_client()
    if not claude_key:
        log.warning(
            "no Claude API key found: run `make setup` locally (bring your own key), or set the "
            "ANTHROPIC_API_KEY secret in the host's environment and redeploy"
        )
    answerer = Answerer(retriever, client, edition=source["edition"])
    return create_app(
        answerer, chunks, source["edition"], Settings.from_env(), claude_key=claude_key
    )
