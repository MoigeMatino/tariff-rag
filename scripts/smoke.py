"""Smoke test for a running service: local, in Docker or deployed.

    make smoke URL=https://...            free: /health, the page, a chunk, a validation error
    make smoke URL=https://... ARGS=--ask also asks one real question (one Claude call, about $0.01)

Uses only the standard library, so it runs anywhere Python does. Exits 1 on the first failure.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

QUESTION = "How much is the annual rental for a large safe deposit locker?"


def request(base: str, path: str, body: dict | None = None, timeout: float = 90):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base.rstrip("/") + path,
        data=data,
        headers={"Content-Type": "application/json"} if data else {},
        method="POST" if data else "GET",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, headers, text = r.status, r.headers, r.read().decode()
    except urllib.error.HTTPError as e:
        status, headers, text = e.code, e.headers, e.read().decode()
    return status, headers, text, time.perf_counter() - started


def wait_for_health(base: str, wait: float):
    """Polls /health until it answers 200 or `wait` seconds pass.

    A service that is still starting (a fresh container, or a Render free instance waking up)
    refuses or drops connections, or answers 502/503, for a while; none of that is a failure yet.
    """
    deadline = time.monotonic() + wait
    started = time.perf_counter()
    while True:
        try:
            status, headers, text, _ = request(base, "/health", timeout=30)
            if status == 200:
                return status, text, time.perf_counter() - started
            last = f"HTTP {status}"
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            last = type(e).__name__
        if time.monotonic() > deadline:
            return None, last, time.perf_counter() - started
        time.sleep(3)


def check(name: str, ok: bool, detail: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    if not ok:
        sys.exit(1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url", help="base URL, for example http://localhost:8000")
    parser.add_argument("--ask", action="store_true", help="also ask one real question (paid)")
    parser.add_argument(
        "--wait", type=float, default=300, help="seconds to wait for the service to start"
    )
    args = parser.parse_args()

    # A fresh container or a sleeping free instance takes minutes to start; wait for it.
    status, text, secs = wait_for_health(args.url, args.wait)
    check("health", status == 200, f"{status or 'no answer'} after {secs:.1f}s: {text}")
    health = json.loads(text)

    status, headers, text, secs = request(args.url, "/")
    check(
        "page",
        status == 200 and "Tariff guide assistant" in text,
        f"{status} in {secs:.1f}s, {len(text)} bytes",
    )
    csp = headers.get("Content-Security-Policy", "")
    check("page policy", "script-src 'self'" in csp, csp or "missing")

    status, _, text, secs = request(args.url, "/chunks/safe-deposit-locker-01")
    check("chunk", status == 200 and "KES. 5,500" in text, f"{status} in {secs:.1f}s")

    status, _, _, secs = request(args.url, "/ask", {"question": " "})
    check("blank question rejected", status == 422, f"{status} in {secs:.1f}s, no Claude call")

    # Presence only: /health never returns the key itself. CI runs the image without a key, so
    # a missing key is reported, and fails only when a real question is asked.
    has_key = health.get("claude_key")
    print(f"INFO  Claude key: {'set' if has_key else 'not set (bring your own key: make setup)'}")
    if args.ask:
        check("claude key set", bool(has_key), "needed to ask a real question")
        status, _, text, secs = request(args.url, "/ask", {"question": QUESTION})
        body = json.loads(text)
        answered = status == 200 and not body.get("fallback")
        check("ask", answered, f"{status} in {secs:.1f}s {text[:300]}")

    print(f"OK: {health['edition']}, {health['chunks']} chunks, {health['retriever']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
