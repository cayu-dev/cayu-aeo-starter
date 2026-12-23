"""Where an approved suggestion goes: here, a GitHub issue. It is the agent's one effect, and publishes nothing.

To send approved suggestions somewhere else, change this file. The rest of the agent uses only `TOOL`, `SHOWN`,
`WHAT_HAPPENS`, `connect`, `problem`, `arguments` and `only_shown`."""

from __future__ import annotations

from typing import Any

from cayu import CayuApp, Tool, ToolEffect, ToolResult, ToolSpec
from cayu.connectors.github import MAX_BODY_BYTES, GitHubClient, Marker, connections_from_environment, file_issue_once, plain_text
from cayu.runtime import ExecutionProfileBehaviorIdentity

from configuration.aeo import github_repository
from domain.suggestions import suggestion_text

# What the page says above the suggestions.
WHAT_HAPPENS = "A suggestion you approve becomes a GitHub issue. Nothing is ever published."


def connect(app: CayuApp) -> None:
    """What Cayu Cloud has to connect for it."""

    app.require_connection("github", description="Opens an issue for each suggestion a person approves")


def github_client() -> GitHubClient | None:
    """GitHub as this process reaches it: Cayu Cloud's connection, or `GITHUB_TOKEN`."""

    connections = connections_from_environment(permissions={"issues": "write"})
    return None if connections is None else GitHubClient(connections)


async def problem() -> str | None:
    """Why an approved suggestion couldn't be sent now, or None. Then nobody is asked to approve one."""

    if github_repository() is None:
        return "These are only shown. Connect a GitHub repository to approve one and have it opened as an issue."
    try:
        github = github_client()
        if github is None:
            return "These are only shown, because GitHub isn't connected."
        # It signs in rather than looking at the settings: on Cayu Cloud those are there even when
        # no GitHub is connected.
        await github.login()
    except Exception as error:  # Whatever the reason, the pass goes on and shows it.
        return f"These are only shown, because GitHub isn't connected ({error})."
    return None


class OpenSuggestionIssue(Tool):
    spec = ToolSpec(
        name="open_suggestion_issue",
        description="Open a GitHub issue for one suggestion.",
        # The issue carries a hidden marker, so a repeat finds it instead of opening another.
        effect=ToolEffect.IDEMPOTENT,
        input_schema={
            "type": "object",
            "properties": {
                "repository": {"type": "string", "minLength": 1},
                "suggestion_id": {"type": "string", "minLength": 1},
                "title": {"type": "string", "minLength": 1},
                "body": {"type": "string", "minLength": 1},
            },
            "required": ["repository", "suggestion_id", "title", "body"],
            "additionalProperties": False,
        },
        execution_profile_identity=ExecutionProfileBehaviorIdentity(
            name="aeo.open_suggestion_issue", behavior_version="2", implementation_version="1"
        ),
        # One line with a link; Cayu reserves at least this much for any tool.
        max_terminal_payload_bytes=65536,
    )

    async def run(self, ctx: Any, args: dict[str, Any]) -> ToolResult:
        github = github_client()
        if github is None:
            return ToolResult(content="GitHub isn't connected.", is_error=True)
        written = await file_issue_once(
            github, args["repository"], args["title"], args["body"],
            _marker(args["suggestion_id"]), login=await github.login(),
        )  # fmt: skip
        # The page links to `url`.
        return ToolResult(content=f"Opened {written.url}", structured={"url": written.url})


TOOL = OpenSuggestionIssue
# What a person sees before they decide: everything that leaves.
SHOWN = ("repository", "title", "body")
CUT = "\n\n(Cut here, because GitHub takes no longer issue. The report has the rest.)"


def text(suggestion: dict[str, Any], asked_at: str) -> str:
    """The exact text that is sent. Assistants' words are in it, and none of them may mention anyone."""

    whole = plain_text(suggestion_text(suggestion, asked_at))
    encoded = whole.encode()
    # Cut here and not by the connector, so that the person approves what is sent.
    room = MAX_BODY_BYTES - len(f"\n\n{_marker(suggestion['id']).text}".encode())
    if len(encoded) <= room:
        return whole
    return encoded[: room - len(CUT.encode())].decode(errors="ignore").rstrip() + CUT


def _marker(suggestion_id: str) -> Marker:
    return Marker(f"aeo:{suggestion_id}")


def arguments(suggestion: dict[str, Any], asked_at: str) -> dict[str, Any]:
    """What the tool is called with, once it is approved."""

    return {
        "repository": github_repository(),
        "suggestion_id": suggestion["id"],
        "title": suggestion["title"],
        "body": text(suggestion, asked_at),
    }


def only_shown(report: dict[str, Any], why: str) -> dict[str, Any]:
    """The report's suggestions with nobody asked about them, each with the text that would be sent."""

    suggestions = [{**item, "text": text(item, report["asked_at"]), "proposal": None} for item in report["suggestions"]]
    return {"suggestions": suggestions, "approving": why}
