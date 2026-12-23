"""What needs a person: every call of a tool that changes something outside the agent."""

from cayu.runtime import ExecutionProfileBehaviorIdentity
from cayu.tools import EveryCallRule, ParameterConstrainedToolPolicy, StaticToolPolicy, ToolPolicy, ToolPolicyDecision


def build_tool_policy(external_tool_names: tuple[str, ...]) -> ToolPolicy:
    if not external_tool_names:
        return StaticToolPolicy()
    return ParameterConstrainedToolPolicy(
        {name: (EveryCallRule(),) for name in external_tool_names},
        decision=ToolPolicyDecision.REQUIRE_APPROVAL,
        # A name of its own, so an approval still works after a restart.
        execution_profile_identity=ExecutionProfileBehaviorIdentity(
            name="aeo.external_tools_are_approved", behavior_version="1", implementation_version="1"
        ),
    )
