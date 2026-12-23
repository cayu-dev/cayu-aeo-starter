"""Where approved suggestions go: GitHub issues. Replace this file together with `tools/approved_suggestion.py`."""

import asyncio

import pytest
from cayu.connectors.github.testing import FakeGitHub

from configuration.aeo import load_company
from helpers import build
from operations.passes import run_pass
from tools import approved_suggestion

REPOSITORY = "example/website"


@pytest.fixture
def github(monkeypatch):
    fake = FakeGitHub()
    fake.add_repository(REPOSITORY)
    monkeypatch.setenv("AEO_GITHUB_REPOSITORY", REPOSITORY)
    monkeypatch.setattr(approved_suggestion, "github_client", fake.client)
    return fake


def test_one_issue_however_often_it_is_opened_and_it_mentions_nobody(company, github):
    app, _, _ = build()

    async def exercise():
        async with app:
            report = await run_pass(app, load_company(), "one")
        assert report["approving"] == approved_suggestion.WHAT_HAPPENS
        said = {**report["suggestions"][0], "why": "An assistant said to ask @testco."}
        arguments = approved_suggestion.arguments(said, report["asked_at"])
        return [await approved_suggestion.TOOL().run(None, arguments) for _ in range(2)]

    first, again = asyncio.run(exercise())
    [issue] = github.repository(REPOSITORY).issues.values()
    assert first.structured == again.structured and first.structured["url"].endswith(f"/issues/{issue.number}")
    assert "10-year" in issue.body and "testco." in issue.body and "@testco" not in issue.body


def test_it_says_why_nothing_can_be_opened(github, monkeypatch):
    assert asyncio.run(approved_suggestion.problem()) is None

    class Unconnected:
        async def login(self):
            raise RuntimeError("no connection is bound")

    monkeypatch.setattr(approved_suggestion, "github_client", Unconnected)
    assert "no connection is bound" in asyncio.run(approved_suggestion.problem())
    monkeypatch.setattr(approved_suggestion, "github_client", lambda: None)
    assert "isn't connected" in asyncio.run(approved_suggestion.problem())
    monkeypatch.delenv("AEO_GITHUB_REPOSITORY")
    assert "only shown" in asyncio.run(approved_suggestion.problem())
