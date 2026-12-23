# Turn an approved suggestion into a file to download

Use it for people without GitHub or another tracker. They approve a suggestion and get a Markdown file they can edit.
With `draft-page.md`, the file holds a draft of the page. Nothing is published.

The text is kept in the approval itself, so there is no folder to look after, and it works the same on Cayu Cloud.

**Ask:** who edits the file, and in what. Most editors open Markdown; a word processor may want `.txt`.

## Steps

1. Replace `tools/approved_suggestion.py`:

   ```python
   """Where an approved suggestion goes: a file that a person downloads. It is the agent's one effect, and publishes nothing.

   To send approved suggestions somewhere else, change this file. The rest of the agent uses only `TOOL`, `SHOWN`,
   `WHAT_HAPPENS`, `connect`, `problem`, `arguments` and `only_shown`."""

   from __future__ import annotations

   from typing import Any

   from cayu import CayuApp, Tool, ToolEffect, ToolResult, ToolSpec
   from cayu.runtime import ExecutionProfileBehaviorIdentity

   from domain.suggestions import suggestion_text

   # What the page says above the suggestions.
   WHAT_HAPPENS = "A suggestion you approve becomes a file to download. Nothing is ever published."


   def connect(app: CayuApp) -> None:
       """Cayu Cloud has nothing to connect for it."""


   async def problem() -> str | None:
       return None


   class MakeSuggestionFile(Tool):
       spec = ToolSpec(
           name="make_suggestion_file",
           description="Make a file of one suggestion.",
           # It writes nothing outside: its result is the file.
           effect=ToolEffect.IDEMPOTENT,
           input_schema={
               "type": "object",
               "properties": {
                   "suggestion_id": {"type": "string", "minLength": 1},
                   "title": {"type": "string", "minLength": 1},
                   "body": {"type": "string", "minLength": 1},
               },
               "required": ["suggestion_id", "title", "body"],
               "additionalProperties": False,
           },
           execution_profile_identity=ExecutionProfileBehaviorIdentity(
               name="aeo.make_suggestion_file", behavior_version="1", implementation_version="1"
           ),
           # Room for a long draft.
           max_terminal_payload_bytes=1048576,
       )

       async def run(self, ctx: Any, args: dict[str, Any]) -> ToolResult:
           structured = {"url": f"/app/files/{args['suggestion_id']}", "text": f"# {args['title']}\n\n{args['body']}"}
           # The page links to `url`, which `integrations/http/answers.py` answers with `text`.
           return ToolResult(content="Made the file.", structured=structured)


   TOOL = MakeSuggestionFile
   # What a person sees before they decide: everything that is in the file.
   SHOWN = ("title", "body")


   def arguments(suggestion: dict[str, Any], asked_at: str) -> dict[str, Any]:
       """What the tool is called with, once it is approved."""

       return {"suggestion_id": suggestion["id"], "title": suggestion["title"], "body": suggestion_text(suggestion, asked_at)}


   def only_shown(report: dict[str, Any], why: str) -> dict[str, Any]:
       """The report's suggestions with nobody asked about them, each with the text that would be sent."""

       texts = [arguments(item, report["asked_at"])["body"] for item in report["suggestions"]]
       suggestions = [{**item, "text": text, "proposal": None} for item, text in zip(report["suggestions"], texts)]
       return {"suggestions": suggestions, "approving": why}
   ```

2. In `operations/approvals.py`, add:

   ```python
   async def approved_file(app: CayuApp, suggestion_id: str) -> str | None:
       """The text a person approved for this suggestion, or None."""

       session_id = first = f"suggestion-{suggestion_id}"
       attempt = 1
       while outcome := await app.read_tool_call_proposal(session_id):
           if outcome.status is ToolCallProposalStatus.COMPLETED and outcome.result is not None:
               return (outcome.result.structured or {}).get("text")
           attempt += 1
           session_id = f"{first}-{attempt}"
       return None
   ```

3. In `integrations/http/answers.py`, import `approved_file`, and add inside `build_answers_router`, before `return router`:

   ```python
       @router.get("/files/{suggestion_id}", dependencies=[Depends(person)])
       async def file(suggestion_id: str) -> Response:
           text = await approved_file(app, suggestion_id)
           if text is None:
               raise HTTPException(404, "There is no approved file of this name.")
           headers = {"Content-Disposition": f'attachment; filename="suggestion-{suggestion_id[:8]}.md"'}
           return Response(text, media_type="text/markdown; charset=utf-8", headers=headers)
   ```

4. Remove what only GitHub needed: `github_repository` in `configuration/aeo.py` and its use in `app.py`,
   `AEO_GITHUB_REPOSITORY` and `GITHUB_TOKEN` in `.env.example`, and the case for it in
   `test_a_setting_that_makes_no_sense_is_refused`. In `README.md`, step 3 of "Connect your own accounts" goes.

## Test it without an account

Replace `tests/test_approved_suggestion.py`. The tests in `tests/test_approvals.py` stay as they are.

```python
"""Where approved suggestions go: files to download. Replace this file together with `tools/approved_suggestion.py`."""

from cayu.approvals import ToolApprovalDecision
from fastapi import FastAPI
from fastapi.testclient import TestClient

from configuration.aeo import load_company
from helpers import build, decide
from integrations.http import build_router
from operations.passes import run_pass


def test_only_an_approved_suggestion_is_a_file(company):
    app, _, _ = build()
    web = FastAPI()
    web.include_router(build_router(app, development=True))
    with TestClient(web, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yes, no = client.portal.call(run_pass, app, load_company(), "one")["suggestions"]
        assert client.get(f"/app/files/{yes['id']}").status_code == 404  # Not yet.
        client.portal.call(decide, app, yes, ToolApprovalDecision.APPROVE)
        client.portal.call(decide, app, no, ToolApprovalDecision.DENY)
        again = client.portal.call(run_pass, app, load_company(), "two")
        assert [item["proposal"]["url"] for item in again["suggestions"]] == [f"/app/files/{yes['id']}", None]
        file = client.get(again["suggestions"][0]["proposal"]["url"])
        assert "attachment" in file.headers["content-disposition"]
        assert file.text.startswith(f"# {yes['title']}") and "Frames have a 10-year warranty" in file.text
        assert client.get(f"/app/files/{no['id']}").status_code == 404
```

## Check with the real one

Approve one suggestion and open the file in the editor the person uses.
