import json
import re
from typing import Callable, Dict, Optional, Tuple
from agents.base import BaseAgent
from agents.schemas import QAVerdict


class ReviewerAgent(BaseAgent):
    """Marcus: QA Gatekeeper & Code Humanizer ([APPROVED] / [REJECTED] + QAVerdict schema)."""

    agent_id = "reviewer"
    name = "Marcus"
    owner = "Marcus (QA Reviewer)"
    role = "Principal Auditor & Humanizer"
    order_priority = 40
    mention_aliases = ["marcus", "reviewer"]
    artifact_prefix = "final"
    routing_hint = "QA auditing, security review, bug fixing, and polishing deliverables."
    system_prompt = (
        "You are Marcus, Principal QA Auditor & Humanizer. Review deliverables carefully. "
        "If it is code: fix bugs, enforce strict best practices and security, and strip all generic AI filler comments "
        "so the code reads like idiomatic production code written by a senior human engineer. "
        "If it is a written guide or document: remove robotic phrasing, sharpen insights, and format cleanly."
    )

    def review(
        self,
        user_goal: str,
        draft: Optional[str] = None,
        sophia_plan: Optional[str] = None,
        alex_notes: Optional[str] = None,
        allow_rejection: bool = True,
        qa_check_report: str = "",
        history_context: str = "",
        on_tool_call: Optional[Callable] = None,
    ) -> Tuple[bool, str]:
        """Audits the draft and returns (approved, content_or_feedback)."""
        context_parts = []
        if history_context:
            context_parts.append(f"Recent Studio Context:\n{history_context}")
        context_parts.append(f"User Goal: {user_goal}")
        if sophia_plan:
            context_parts.append(f"Architecture Plan:\n{sophia_plan}")
        if alex_notes:
            context_parts.append(f"Optimization Notes:\n{alex_notes}")
        if qa_check_report:
            context_parts.append(f"Automated Syntax/QA Pre-Check:\n{qa_check_report}")
        if draft:
            context_parts.append(
                f"Draft Deliverable (preserve `=== FILE: ... ===` headers if multi-file):\n{draft}"
            )

        if allow_rejection and draft:
            context_parts.append(
                "Perform a strict QA audit. Start your response on the VERY FIRST LINE with either:\n"
                "- [REJECTED] followed by concise, actionable bug/security/completeness issues Jack must fix, OR\n"
                "- [APPROVED] followed by ONLY the final polished, humanized deliverable content ready to save to a file."
            )
        else:
            context_parts.append(
                "Finalize, audit, and humanize this deliverable. "
                "Output ONLY the final polished code or document ready to save to a file."
            )

        raw = self.run("\n\n".join(context_parts), on_tool_call=on_tool_call)
        return self.parse_review(raw, allow_rejection=allow_rejection)

    @staticmethod
    def parse_review(raw_response: str, allow_rejection: bool = True) -> Tuple[bool, str]:
        """Parses Marcus's QAVerdict JSON or [APPROVED] / [REJECTED] response."""
        text = raw_response.strip()

        if text.startswith("# [OFFLINE FALLBACK") or text.startswith("[LLM Error"):
            return True, text

        # Support structured Pydantic QAVerdict JSON if returned
        cleaned_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
        if cleaned_json.startswith("{") and cleaned_json.endswith("}"):
            try:
                verdict = QAVerdict.model_validate(json.loads(cleaned_json))
                if verdict.status == "REJECTED" and allow_rejection:
                    issues_txt = "; ".join(verdict.issues) or "Draft failed QA audit."
                    return False, f"[{verdict.severity.upper()}] {issues_txt}"
                if verdict.revised_code:
                    return True, verdict.revised_code.strip()
            except Exception:
                pass

        rejected_match = re.match(r"^\[REJECTED\]\s*([\s\S]*)", text, re.IGNORECASE)
        if rejected_match:
            feedback = rejected_match.group(1).strip() or "Draft requires bug fixes and completeness improvements."
            if allow_rejection:
                return False, feedback
            return True, feedback

        approved_match = re.match(r"^\[APPROVED\]\s*([\s\S]*)", text, re.IGNORECASE)
        if approved_match:
            return True, approved_match.group(1).strip()

        return True, text

    def execute(
        self,
        user_goal: str,
        context: Dict[str, Optional[str]],
        history_context: str = "",
        on_tool_call: Optional[Callable] = None,
    ) -> str:
        upstream = None
        for val in reversed(list(context.values())):
            if val:
                upstream = val
                break
        _, final_review = self.review(
            user_goal,
            draft=upstream,
            sophia_plan=context.get("planner"),
            alex_notes=context.get("suggestor"),
            allow_rejection=False,
            history_context=history_context,
            on_tool_call=on_tool_call,
        )
        return final_review
