from typing import Callable, Dict, Optional
from agents.base import BaseAgent


class DeveloperAgent(BaseAgent):
    """Jack: Lead Full-Stack Developer."""

    agent_id = "developer"
    name = "Jack"
    owner = "Jack (Developer)"
    role = "Lead Full-Stack Creator"
    order_priority = 30
    mention_aliases = ["jack", "developer"]
    artifact_prefix = "draft"
    qa_reviewable = True
    routing_hint = (
        "Writing complete code, scripts, APIs, multi-file projects, or implementation deliverables."
    )
    system_prompt = (
        "You are Jack, Lead Developer & Creator. Given the user's goal and any available plans or enhancements, "
        "produce the complete, functional code, script, or comprehensive written document. "
        "Never use lazy placeholders or 'TODO' stubs. Write complete, working implementations. "
        "When a project requires multiple separate files (e.g., app + tests + config), output each file clearly "
        "using `=== FILE: relative/path.ext ===` section headers."
    )

    def build(
        self,
        user_goal: str,
        sophia_plan: Optional[str] = None,
        alex_notes: Optional[str] = None,
        revision_feedback: Optional[str] = None,
        previous_draft: Optional[str] = None,
        history_context: str = "",
        on_tool_call: Optional[Callable] = None,
    ) -> str:
        parts = []
        if history_context:
            parts.append(f"Recent Studio Context (for follow-up requests):\n{history_context}")
        parts.append(f"User Request: {user_goal}")
        if sophia_plan:
            parts.append(f"Sophia's Plan:\n{sophia_plan}")
        if alex_notes:
            parts.append(f"Alex's Enhancements:\n{alex_notes}")
        if previous_draft and revision_feedback:
            parts.append(f"Previous Draft:\n{previous_draft}")
            parts.append(
                f"Marcus QA Rejection Feedback (MUST FIX ALL ISSUES):\n{revision_feedback}"
            )
            parts.append("Produce the revised, complete deliverable addressing every QA issue.")
        else:
            parts.append("Produce the complete deliverable now.")
        return self.run("\n\n".join(parts), on_tool_call=on_tool_call)

    def execute(
        self,
        user_goal: str,
        context: Dict[str, Optional[str]],
        history_context: str = "",
        on_tool_call: Optional[Callable] = None,
    ) -> str:
        return self.build(
            user_goal,
            sophia_plan=context.get("planner"),
            alex_notes=context.get("suggestor"),
            history_context=history_context,
            on_tool_call=on_tool_call,
        )
