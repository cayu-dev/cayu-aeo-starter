"""Where approved suggestions go: GitHub issues. Replace this file together with `tools/approved_suggestion.py`."""

import asyncio
from html import unescape

import pytest
from cayu.connectors.github.testing import FakeGitHub

from configuration.aeo import load_company
from helpers import build, shown
from operations.approvals import propose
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


def test_a_suggestion_too_long_for_github_is_cut_before_it_is_approved(company, github):
    app, _, _ = build()

    async def exercise():
        async with app:
            report = await run_pass(app, load_company(), "one")
            # More of the same mistake than one issue can hold.
            long = {**report["suggestions"][0], "id": "long"}
            long["statements"] = [{**item, "quote": "Testco gibt fünf Jahre. " * 50} for item in long["statements"]] * 100
            arguments = approved_suggestion.arguments(long, report["asked_at"])
            await approved_suggestion.TOOL().run(None, arguments)
            asked = await propose(app, long, report["asked_at"])
            view = await shown(app, {"proposal": asked})
            return arguments["body"], asked, {field.label: unescape(field.text) for field in view.fields}

    approved, asked, readable = asyncio.run(exercise())
    [issue] = github.repository(REPOSITORY).issues.values()
    assert approved.endswith(approved_suggestion.CUT) and issue.body.startswith(approved)
    assert "too long for one comment" not in issue.body
    # The person who decides sees exactly what would be sent, however long it is.
    assert asked["status"] == "pending_approval" and readable["body"] == approved


def test_what_waits_from_the_version_that_cut_it_later_is_asked_again(company, github, monkeypatch):
    monkeypatch.setattr("configuration.storage.LOCAL_DATABASE_PATH", company.parent / "cayu.db")
    monkeypatch.delenv("CAYU_DATABASE_URL", raising=False)

    async def one_pass(run):
        app, _, _ = build(session_store=None, task_store=None)
        async with app:
            return (await run_pass(app, load_company(), run))["suggestions"][0]["proposal"]

    spec = approved_suggestion.TOOL.spec
    before = spec.model_copy(update={"execution_profile_identity": spec.execution_profile_identity.model_copy(update={"behavior_version": "1"})})
    with monkeypatch.context() as old:
        old.setattr(approved_suggestion.TOOL, "spec", before)
        first = asyncio.run(one_pass("one"))
    again, later = asyncio.run(one_pass("two")), asyncio.run(one_pass("three"))
    assert first["status"] == again["status"] == "pending_approval"
    assert again["session_id"] == first["session_id"] + "-2" and later == again  # Asked anew, once.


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
