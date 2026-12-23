"""What needs a person: nothing is sent before a yes, once after it, and never after a no. These tests don't
depend on where suggestions go; `test_approved_suggestion.py` is about that."""

import asyncio
from html import unescape

from cayu import ToolResult
from cayu.approvals import ToolApprovalDecision
from cayu.server import create_server
from cayu.server.auth import AuthContext
from cayu.server.config import AuthenticatedAccess, ServerConfig
from fastapi.testclient import TestClient

import configuration.aeo as settings
from configuration.aeo import load_company
from helpers import build, decide, real_model, shown
from operations.passes import run_pass
from tools import approved_suggestion


def test_nothing_is_sent_until_approved_and_an_answer_is_never_asked_for_again(company, sent):
    app, _, _ = build()

    async def exercise():
        async with app:
            first = await run_pass(app, load_company(), "one")
            assert {s["proposal"]["status"] for s in first["suggestions"]} == {"pending_approval"} and not sent
            again = await run_pass(app, load_company(), "two")
            assert [s["proposal"] for s in again["suggestions"]] == [s["proposal"] for s in first["suggestions"]]
            await decide(app, first["suggestions"][0], ToolApprovalDecision.APPROVE)
            await decide(app, first["suggestions"][1], ToolApprovalDecision.DENY, "Not our market.")
            return first, await run_pass(app, load_company(), "three")

    first, last = asyncio.run(exercise())
    approved, denied = [s["proposal"] for s in last["suggestions"]]
    assert (approved["status"], approved["url"]) == ("completed", "https://sent.example/1")
    assert (denied["status"], denied["reason"]) == ("denied", "Not our market.")
    assert sent == [approved_suggestion.arguments(first["suggestions"][0], first["asked_at"])]


def test_the_person_sees_everything_that_is_sent(company, sent):
    app, _, _ = build()

    async def exercise():
        async with app:
            report = await run_pass(app, load_company(), "one")
            view = await shown(app, report["suggestions"][0])
            return report, unescape(" ".join(field.text for field in view.fields))

    report, seen = asyncio.run(exercise())
    arguments = approved_suggestion.arguments(report["suggestions"][0], report["asked_at"])
    assert all(str(arguments[name]).strip() in seen for name in approved_suggestion.SHOWN)
    assert set(arguments) - set(approved_suggestion.SHOWN) <= {"suggestion_id"}


def test_a_signed_in_person_reads_and_approves_through_the_server(company, sent):
    async def someone(request):
        return AuthContext(subject="ada", claims={"role": "admin"})

    app, _, _ = build()
    with TestClient(create_server(app, config=ServerConfig(access=AuthenticatedAccess(dependency=someone)))) as client:
        client.portal.call(run_pass, app, load_company(), "one")
        item = client.get("/api/inbox").json()["items"][0]
        review = client.get(f"/api/sessions/{item['session_id']}/human-review", params={"purpose": "approvals"}).json()
        body = {"decision": "approve", "review_reference": review["reference"]}
        settled = client.post(f"/api/inbox/{item['id']}/settle", json=body)
        assert settled.status_code == 200, settled.text
        again = client.portal.call(run_pass, app, load_company(), "two")
    assert len(sent) == 1
    assert sorted(s["proposal"]["status"] for s in again["suggestions"]) == ["completed", "pending_approval"]


def test_an_approval_that_could_not_be_carried_out_is_asked_again(company, sent, monkeypatch):
    async def broken(self, ctx, args):
        return ToolResult(content="No such place.", is_error=True)

    monkeypatch.setattr(approved_suggestion.TOOL, "run", broken)
    app, _, _ = build()

    async def exercise():
        async with app:
            first = await run_pass(app, load_company(), "one")
            await decide(app, first["suggestions"][0], ToolApprovalDecision.APPROVE)
            return first, await run_pass(app, load_company(), "two")

    first, again = asyncio.run(exercise())
    asked = again["suggestions"][0]["proposal"]
    assert asked["status"] == "pending_approval"
    assert asked["session_id"] == first["suggestions"][0]["proposal"]["session_id"] + "-2"


def test_no_approval_is_asked_for_that_could_not_be_carried_out(company, sent, monkeypatch):
    async def problem():
        return "The place is closed."

    monkeypatch.setattr(approved_suggestion, "problem", problem)
    app, _, _ = build()

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert report["approving"] == "The place is closed."
    # The text that would be sent can still be read.
    assert all(item["proposal"] is None and item["title"] and item["text"] for item in report["suggestions"])


def test_an_approval_survives_a_restart_with_another_budget_and_guidance(company, sent, monkeypatch):
    monkeypatch.delenv("CAYU_DATABASE_URL", raising=False)
    monkeypatch.setattr("configuration.storage.LOCAL_DATABASE_PATH", company.parent / "cayu.db")
    monkeypatch.setenv("CAYU_MODEL", "gpt-6.3-astra")

    async def restarted(work):
        app, _, _ = build(provider=real_model("openai"), session_store=None, task_store=None)
        async with app:
            return await work(app)

    asyncio.run(restarted(lambda app: run_pass(app, load_company(), "one")))
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "50")
    waiting = asyncio.run(restarted(lambda app: run_pass(app, load_company(), "two")))
    guidance = company.parent / "guidance.md"
    guidance.write_text("We changed our mind.")
    monkeypatch.setattr(settings, "GUIDANCE", guidance)
    asyncio.run(restarted(lambda app: decide(app, waiting["suggestions"][0], ToolApprovalDecision.APPROVE)))
    assert len(sent) == 1
