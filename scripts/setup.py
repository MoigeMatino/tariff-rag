"""Bring your own key: save a Claude API key for running this project locally.

    make setup                 ask for the key, check it, save it in .env
    make setup ARGS=--check    check the key already saved, change nothing

The key is typed with hidden input, checked with a call that costs nothing (listing models), and
written to .env with permissions 600, so only this user can read it. It is never printed, not even
in part. .env is ignored by git, so it cannot be committed.
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
KEY_VAR = "ANTHROPIC_API_KEY"
CONSOLE_URL = "https://console.anthropic.com/settings/keys"

# Anthropic API keys start with "sk-ant-" and contain no spaces. Checking the shape first catches
# a pasted command, an empty paste or a key from another provider without a network call.
KEY_SHAPE = re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")

WORKS, REJECTED, UNCHECKED = "works", "rejected", "unchecked"


def looks_like_key(text: str) -> bool:
    return KEY_SHAPE.fullmatch(text) is not None


def read_env(path: Path) -> list[str]:
    return path.read_text().splitlines() if path.exists() else []


def saved_key(lines: list[str]) -> str | None:
    for line in lines:
        name, sep, value = line.partition("=")
        if sep and name.strip() == KEY_VAR and value.strip():
            return value.strip().strip("\"'")
    return None


def with_key(lines: list[str], key: str) -> list[str]:
    """The .env lines with the key set: replaces an existing line, or adds one; others kept."""
    out, replaced = [], False
    for line in lines:
        if line.partition("=")[0].strip() == KEY_VAR:
            if not replaced:
                out.append(f"{KEY_VAR}={key}")
                replaced = True
            continue  # drop duplicates, so the file has exactly one key line
        out.append(line)
    if not replaced:
        out.append(f"{KEY_VAR}={key}")
    return out


def write_env(path: Path, lines: list[str]) -> None:
    """Writes .env readable and writable by this user only (600), from the first byte."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path, 0o600)  # an existing file keeps its old mode through O_TRUNC; set it again


def check_key(
    key: str, make_client: Callable[..., anthropic.Anthropic] = anthropic.Anthropic
) -> str:
    """WORKS, REJECTED or UNCHECKED (network trouble). Listing models costs nothing."""
    try:
        make_client(api_key=key, max_retries=1, timeout=20).models.list(limit=1)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return REJECTED
    except (anthropic.APIConnectionError, anthropic.APIStatusError):
        return UNCHECKED
    return WORKS


def say_result(result: str) -> None:
    if result == WORKS:
        print("Key works ✓")
    elif result == REJECTED:
        print(f"Anthropic rejected this key. Check it, or create a new one at {CONSOLE_URL}")
    else:
        print("Could not reach Anthropic to check the key (network problem). Try again later.")


def run_check(path: Path) -> int:
    key = saved_key(read_env(path))
    if not key:
        print(f"No key saved in {path.name} yet. Run: make setup")
        return 1
    result = check_key(key)
    say_result(result)
    return 0 if result == WORKS else 1


def run_setup(path: Path, ask_secret=getpass.getpass, ask=input) -> int:
    print("Bring your own key: this project calls Claude with your own API key.")
    print(f"Create one at {CONSOLE_URL} (set a monthly spend limit there too).")
    print(f"It is saved only in {path.name} on this computer and sent only to Anthropic.\n")

    lines = read_env(path)
    if saved_key(lines):
        if ask(f"A key is already saved in {path.name}. Replace it? [y/N] ").strip().lower() != "y":
            print("Kept the saved key. Check it with: make setup ARGS=--check")
            return 0

    key = ask_secret("Paste your Claude API key (hidden as you type): ").strip()
    if not looks_like_key(key):
        print(
            "That doesn't look like an Anthropic API key (they start with sk-ant-). Nothing saved."
        )
        return 1

    result = check_key(key)
    say_result(result)
    if result == REJECTED:
        print("Nothing saved.")
        return 1
    if result == UNCHECKED and ask("Save it anyway? [y/N] ").strip().lower() != "y":
        print("Nothing saved.")
        return 1

    write_env(path, with_key(lines, key))
    print(f"Saved in {path.name} (readable only by you).")
    print("Next: make serve, then open http://localhost:8000/ (restart it if it was running).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="check the saved key, change nothing")
    args = parser.parse_args(argv)
    try:
        return run_check(ENV_PATH) if args.check else run_setup(ENV_PATH)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing saved.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
