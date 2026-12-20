"""Tests for `make setup` (scripts/setup.py): .env editing, file permissions, the key-shape check
and the key check, with a fake client. No network, and no real .env is touched."""

import importlib.util
import stat

import anthropic
import httpx
import pytest

from tariff_rag.api import ROOT

spec = importlib.util.spec_from_file_location("setup_script", ROOT / "scripts" / "setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)

KEY = "sk-ant-api03-" + "a" * 40
OTHER_KEY = "sk-ant-api03-" + "b" * 40


def api_error(cls, status):
    request = httpx.Request("GET", "https://api.anthropic.com/v1/models")
    return cls("error", response=httpx.Response(status, request=request), body=None)


class FakeModels:
    def __init__(self, error=None):
        self.error = error

    def list(self, **kwargs):
        if self.error:
            raise self.error
        return []


def fake_client(error=None):
    def make(**kwargs):
        client = type("FakeClient", (), {})()
        client.models = FakeModels(error)
        return client

    return make


def answers(*replies):
    replies = list(replies)
    return lambda prompt="": replies.pop(0)


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        (KEY, True),
        ("", False),
        ("sk-ant-short", False),
        ("make setup", False),
        ("sk-proj-" + "a" * 40, False),  # another provider's key
        (KEY + " extra", False),
    ],
)
def test_key_shape(text, ok):
    assert setup.looks_like_key(text) is ok


def test_with_key_replaces_the_key_line_and_keeps_the_rest():
    lines = [
        "# comment",
        "ANTHROPIC_API_KEY=old",
        "TARIFF_DAILY_BUDGET_USD=1.00",
        "ANTHROPIC_API_KEY=dup",
    ]
    assert setup.with_key(lines, KEY) == [
        "# comment",
        f"ANTHROPIC_API_KEY={KEY}",
        "TARIFF_DAILY_BUDGET_USD=1.00",
    ]
    assert setup.with_key(["# only a comment"], KEY) == [
        "# only a comment",
        f"ANTHROPIC_API_KEY={KEY}",
    ]


def test_saved_key_ignores_blank_values_and_quotes():
    assert setup.saved_key(["ANTHROPIC_API_KEY="]) is None
    assert setup.saved_key([f'ANTHROPIC_API_KEY="{KEY}"']) == KEY


def test_env_file_is_readable_only_by_its_owner(tmp_path):
    path = tmp_path / ".env"
    path.write_text("OLD=1\n")
    path.chmod(0o644)
    setup.write_env(path, [f"ANTHROPIC_API_KEY={KEY}"])
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text() == f"ANTHROPIC_API_KEY={KEY}\n"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (None, setup.WORKS),
        (api_error(anthropic.AuthenticationError, 401), setup.REJECTED),
        (api_error(anthropic.PermissionDeniedError, 403), setup.REJECTED),
        (anthropic.APIConnectionError(request=httpx.Request("GET", "https://x")), setup.UNCHECKED),
        (api_error(anthropic.InternalServerError, 500), setup.UNCHECKED),
    ],
)
def test_check_key_outcomes(error, expected):
    assert setup.check_key(KEY, make_client=fake_client(error)) == expected


def test_setup_saves_a_working_key_and_never_prints_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(setup, "check_key", lambda key: setup.WORKS)
    path = tmp_path / ".env"
    assert setup.run_setup(path, ask_secret=answers(KEY), ask=answers()) == 0
    assert setup.saved_key(setup.read_env(path)) == KEY
    output = capsys.readouterr().out
    assert "Key works" in output
    assert KEY not in output and KEY[-6:] not in output


def test_setup_saves_nothing_for_a_rejected_or_malformed_key(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    monkeypatch.setattr(setup, "check_key", lambda key: setup.REJECTED)
    assert setup.run_setup(path, ask_secret=answers(KEY), ask=answers()) == 1
    assert setup.run_setup(path, ask_secret=answers("not a key"), ask=answers()) == 1
    assert not path.exists()


def test_setup_asks_before_saving_a_key_it_could_not_check(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    monkeypatch.setattr(setup, "check_key", lambda key: setup.UNCHECKED)
    assert setup.run_setup(path, ask_secret=answers(KEY), ask=answers("n")) == 1
    assert not path.exists()
    assert setup.run_setup(path, ask_secret=answers(KEY), ask=answers("y")) == 0
    assert setup.saved_key(setup.read_env(path)) == KEY


def test_setup_keeps_a_saved_key_unless_told_to_replace_it(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    setup.write_env(path, [f"ANTHROPIC_API_KEY={KEY}"])
    monkeypatch.setattr(setup, "check_key", lambda key: setup.WORKS)
    assert setup.run_setup(path, ask_secret=answers(OTHER_KEY), ask=answers("")) == 0
    assert setup.saved_key(setup.read_env(path)) == KEY
    assert setup.run_setup(path, ask_secret=answers(OTHER_KEY), ask=answers("y")) == 0
    assert setup.saved_key(setup.read_env(path)) == OTHER_KEY


def test_check_mode_reports_a_missing_key(tmp_path, capsys):
    assert setup.run_check(tmp_path / ".env") == 1
    assert "make setup" in capsys.readouterr().out
