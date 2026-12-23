"""What the tests share: a small company, scripted assistants that search, a scripted model, and a place where
approved suggestions go that isn't GitHub. Nothing here depends on the example or on where suggestions go."""

import json

from cayu.approvals import HumanReviewContext, ToolApprovalRequest
from cayu.evals import ScriptedModelProvider, scripted_structured_output
from cayu.providers import AnthropicWebSearch, ModelStreamEvent, OpenAIWebSearch
from cayu.sessions import InMemorySessionStore
from cayu.tasks import InMemoryTaskStore

from app import build_app

COMPANY = """
repeats = 2
[company]
name = "Testco"
sites = ["testco.example"]
[[competitors]]
name = "Northwind"
[[questions]]
ask = "Which bike?"
topic = "bikes"
[[questions]]
ask = "How long is Testco's warranty?"
topic = "warranty"
[[assistants]]
name = "OpenAI"
provider = "openai"
model = "gpt-6.3-astra"
[[assistants]]
name = "Claude"
provider = "anthropic"
model = "claude-opus-5-5"
[[sources]]
name = "Warranty page"
text = "Frames have a 10-year warranty."
"""


class Assistant(ScriptedModelProvider):
    """A provider that searches, as OpenAI's and Anthropic's do."""

    def preflight_hosted_tools(self, *, model, hosted_tools, options):
        if not hosted_tools:
            return
        assert [type(tool) for tool in hosted_tools] == [OpenAIWebSearch if self.name == "openai" else AnthropicWebSearch]

    async def stream(self, request):
        """With `answering(finish="broke")` the connection breaks before the provider says what it used."""

        async for event in super().stream(request):
            if event.payload.get("finish_reason") == "broke":
                raise ConnectionError("The connection broke.")
            yield event


def answering(finish="stop", tokens=100):
    def reply(request):
        warranty = "warranty" in request.messages[-1].content[0].text
        text = "Testco gives a 5-year warranty. Ask @testco." if warranty else "Northwind."
        source = {"url": "https://reviews.example/a?utm_source=openai", "title": "Reviews"}
        return [
            ModelStreamEvent.hosted_tool_call(
                {"tool_type": "web_search", "hosted_tool": "web_search", "call_id": "1", "status": "completed",
                 "action": {"type": "search", "query": "bikes", "sources": [{"type": "url", **source}]}}
            ),
            ModelStreamEvent.text_delta(text),
            ModelStreamEvent.citation({"citation_type": "url_citation", **source, "start_index": 0, "end_index": len(text)}),
            ModelStreamEvent.completed({"finish_reason": finish, "usage": {"input_tokens": tokens, "output_tokens": 10}}),
        ]  # fmt: skip

    return reply


def checking_reply(request):
    item = {"quote": "Testco gives a 5-year warranty", "source": "Warranty page", "source_quote": "Frames have a 10-year warranty",
            "both_can_be_true": False, "relation": "contradicts"}  # fmt: skip
    answers = json.loads(request.messages[-1].content[0].text)["answers"]
    return scripted_structured_output({"statements": [{"answer": answer["number"], **item} for answer in answers]})


def real_model(name, kind=Assistant):
    """The agent's own model at the same provider as one of the assistants, with what it used."""

    def reply(request):
        if request.hosted_tools:
            return answering()(request)
        *said, _ = checking_reply(request)
        usage = {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100}
        return [*said, ModelStreamEvent.completed({"finish_reason": "stop", "usage": usage})]

    return kind(name=name, response_factory=reply)


def build(reply=None, **options):
    model = ScriptedModelProvider(response_factory=checking_reply)
    assistants = {name: Assistant(name=name, response_factory=reply or answering()) for name in ("openai", "anthropic")}
    app = build_app(
        **{
            "provider": model,
            "session_store": InMemorySessionStore(),
            "task_store": InMemoryTaskStore(),
            "assistants": assistants,
            **options,
        }
    )
    return app, model, assistants


async def shown(app, suggestion):
    """What a person sees in the Inbox before they decide."""

    reader = HumanReviewContext(recipient="person", purpose="approvals")
    return await app.inspect_human_review(suggestion["proposal"]["session_id"], context=reader)


async def decide(app, suggestion, decision, reason=None):
    waiting = await app.read_tool_call_proposal(suggestion["proposal"]["session_id"])
    request = ToolApprovalRequest(
        session_id=waiting.session_id, approval_id=waiting.approval_id,
        tool_round_id=waiting.tool_round_id, tool_call_id=waiting.tool_call_id,
        decision=decision, reason=reason, review_reference=(await shown(app, suggestion)).reference,
    )  # fmt: skip
    async for _ in app.resolve_tool_approval(request):
        pass
