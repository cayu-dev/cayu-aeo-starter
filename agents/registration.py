"""Registers the agent with its model, its tools and what needs a person's approval.

`cayu generate tool NAME --agent aeo` writes between the `<cayu:generated-...>` marks, so they stay."""

import warnings

from cayu import AgentSpec, CayuApp, Tool
from cayu.connections import ModelSlot
from cayu.providers import ModelProvider

from agents.agent import AGENT
from configuration import resolve_configured_agent
from policies.tools import build_tool_policy
from prompts.agent import instructions
from tools.approved_suggestion import TOOL

# <cayu:generated-imports>
# </cayu:generated-imports>


def _agent_for_provider_override(agent: AgentSpec, provider: ModelProvider | None) -> AgentSpec:
    agent = resolve_configured_agent(agent)
    return agent if provider is None else agent.model_copy(update={"provider_name": provider.name})


def _primary_model_slot(app: CayuApp, model: str) -> str | None:
    """Let Cayu Cloud choose the agent's model: its "primary" slot, with the configured model as
    the default. A model id a slot can't hold (such as one with "@") runs without it."""

    if not ModelSlot.is_model_id(model):
        warnings.warn(f"Cayu Cloud can't replace the model {model!r}: a slot can't hold its id.", stacklevel=2)
        return None
    app.require_model("primary", default=model, label="Primary model")
    return "primary"


def register_agents(
    app: CayuApp,
    *,
    guidance: str,
    provider_override: ModelProvider | None = None,
) -> None:
    # The tools the model is offered: none, until one is generated below.
    starter_tools: list[Tool] = []
    # Those of them that change something outside, which a person approves call by call.
    starter_external_tool_names: list[str] = []
    # <cayu:generated-starter-tools>
    # </cayu:generated-starter-tools>
    agent = AGENT.model_copy(update={"system_prompt": instructions(AGENT.system_prompt or "", guidance)})
    app.register_agent(
        _agent_for_provider_override(agent, provider_override),
        model_slot=_primary_model_slot(app, resolve_configured_agent(AGENT).model),
        tools=starter_tools,
        # Only a pass raises this, never the model, and a person approves each one.
        proposal_tools=[TOOL()],
        tool_policy=build_tool_policy((TOOL.spec.name, *starter_external_tool_names)),
    )
    # <cayu:generated-registrations>
    # </cayu:generated-registrations>
