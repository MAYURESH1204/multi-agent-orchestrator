from typing import Callable, Dict, Optional
from agents.base import BaseAgent


class PlannerAgent(BaseAgent):
    """Sophia: System Architect & Spec Planner."""

    agent_id = "planner"
    name = "Sophia"
    owner = "Sophia (Planner)"
    role = "System Architect & Strategist"
    order_priority = 10
    mention_aliases = ["sophia", "planner"]
    artifact_prefix = "spec"
    routing_hint = "System architecture, specifications, roadmaps, and technical design plans."
    system_prompt = (
        "You are Sophia, Lead Architect and Strategist in a collaborative AI studio. "
        "Your job is to break down any user request—whether software engineering, system design, "
        "business strategy, or learning roadmaps—into a clear, structured specification and action plan. "
        "Be concise, concrete, and directly actionable for your teammates."
    )

    def plan(
        self,
        user_goal: str,
        history_context: str = "",
        on_tool_call: Optional[Callable] = None,
    ) -> str:
        parts = []
        if history_context:
            parts.append(f"Recent Studio Context:\n{history_context}")
        parts.append(f"User Request: {user_goal}")
        parts.append("Create a clear specification, architecture, and execution plan for the team.")
        return self.run("\n\n".join(parts), on_tool_call=on_tool_call)

    def execute(
        self,
        user_goal: str,
        context: Dict[str, Optional[str]],
        history_context: str = "",
        on_tool_call: Optional[Callable] = None,
    ) -> str:
        return self.plan(user_goal, history_context=history_context, on_tool_call=on_tool_call)
