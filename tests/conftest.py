"""Keeps every test on its own settings, whatever `configuration/aeo.py`, `aeo.toml` and this machine say."""

import pytest
from cayu import ToolResult

import configuration.aeo as settings
from helpers import COMPANY
from tools import approved_suggestion


@pytest.fixture(autouse=True)
def nothing_configured(monkeypatch):
    monkeypatch.setattr(settings, "MADE_UP_ANSWERS", True)
    monkeypatch.setattr(settings, "TIMEZONE", "UTC")
    monkeypatch.setattr(settings, "SCHEDULE", "0 7 * * MON")
    for name in ("AEO_GITHUB_REPOSITORY", "AEO_MONTHLY_BUDGET_USD", "GITHUB_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CAYU_PROVIDER", "CAYU_MODEL"):
        monkeypatch.delenv(name, raising=False)  # Nothing here may reach a real account.


@pytest.fixture
def company(tmp_path, monkeypatch):
    path = tmp_path / "aeo.toml"
    path.write_text(COMPANY)
    monkeypatch.setattr(settings, "COMPANY", path)
    monkeypatch.setattr(settings, "MADE_UP_ANSWERS", False)
    return path


@pytest.fixture
def sent(monkeypatch):
    """Lets suggestions be approved, and notes what is sent instead of sending it, wherever that would be."""

    calls = []

    async def ready():
        return None

    async def run(self, ctx, args):
        calls.append(args)
        return ToolResult(content="Sent.", structured={"url": f"https://sent.example/{len(calls)}"})

    monkeypatch.setattr(approved_suggestion, "problem", ready)
    monkeypatch.setattr(approved_suggestion, "github_repository", lambda: "example/website", raising=False)
    monkeypatch.setattr(approved_suggestion.TOOL, "run", run)
    return calls
