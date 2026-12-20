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


def check(name: str, ok: bool, detail: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    if not ok:
        sys.exit(1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url", help="base URL, for example http://localhost:8000")
    parser.add_argument("--ask", action="store_true", help="also ask one real question (paid)")
    args = parser.parse_args()

    # The first request may wake a sleeping free instance, so it gets a long timeout.
    status, _, text, secs = request(args.url, "/health", timeout=180)
    check("health", status == 200, f"{status} in {secs:.1f}s {text}")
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

    if args.ask:
        status, _, text, secs = request(args.url, "/ask", {"question": QUESTION})
        body = json.loads(text)
        answered = status == 200 and not body.get("fallback")
        check("ask", answered, f"{status} in {secs:.1f}s {text[:300]}")

    print(f"OK: {health['edition']}, {health['chunks']} chunks, {health['retriever']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
