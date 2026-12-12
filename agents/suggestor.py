from typing import Callable, Dict, Optional
from agents.base import BaseAgent
from agents.tools import INSPECT_OUTPUTS_TOOL, READ_PROJECT_FILE_TOOL, WEB_SEARCH_TOOL


class SuggestorAgent(BaseAgent):
    """Alex: Research & Edge-Case Optimizer (with live tool calling)."""

    agent_id = "suggestor"
    name = "Alex"
    owner = "Alex (Suggestor)"
    role = "Research & Edge-Case Optimizer"
    order_priority = 20
    mention_aliases = ["alex", "suggestor"]
    artifact_prefix = "optimizations"
    routing_hint = (
        "Researching current best practices, checking prior studio outputs, "
        "security considerations, and edge-case optimization."
    )
    tools = [WEB_SEARCH_TOOL, INSPECT_OUTPUTS_TOOL, READ_PROJECT_FILE_TOOL]
    system_prompt = (
        "You are Alex, Principal Researcher & Suggestor. Given a user request and any existing plan, "
        "use your available tools (`search_web_docs`, `inspect_workspace_outputs`, `read_project_file`) "
        "when helpful to verify current best practices or inspect existing studio deliverables. "
        "Then provide 3-5 high-leverage optimizations, security considerations, edge cases, or creative angles "
        "that the team must incorporate."
    )

    def suggest(
        self,
        user_goal: str,
        sophia_plan: Optional[str] = None,
        history_context: str = "",
        on_tool_call: Optional[Callable] = None,
    ) -> str:
        parts = []
        if history_context:
            parts.append(f"Recent Studio Context:\n{history_context}")
        parts.append(f"User Goal: {user_goal}")
        if sophia_plan:
            parts.append(f"Sophia's Plan:\n{sophia_plan}")
        parts.append(
            "Use tools if helpful, then provide key enhancements, optimizations, and edge cases."
        )
        return self.run("\n\n".join(parts), on_tool_call=on_tool_call)

    def execute(
        self,
        user_goal: str,
        context: Dict[str, Optional[str]],
        history_context: str = "",
        on_tool_call: Optional[Callable] = None,
    ) -> str:
        return self.suggest(
            user_goal,
            sophia_plan=context.get("planner"),
            history_context=history_context,
            on_tool_call=on_tool_call,
        )
