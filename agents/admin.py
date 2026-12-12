import json
import re
from typing import Dict, List
from agents.base import BaseAgent
from agents.schemas import RoutingPlan


class AdminAgent(BaseAgent):
    """Admin: Scalable Dynamic JSON Router & SysOp (Pydantic-validated)."""

    agent_id = "admin"
    name = "Admin"
    owner = "Admin (SysOp)"
    role = "Orchestrator & DevOps"
    order_priority = 99
    mention_aliases = ["admin"]
    artifact_prefix = "admin_reply"
    routing_hint = "General greetings, operational status, or studio coordination."
    system_prompt = (
        "You are Admin, the Mission Control Orchestrator and SysOp engineer. "
        "Answer operational, infrastructure, or workflow questions concisely and accurately."
    )

    @staticmethod
    def _sort_agents(agent_ids: List[str], available_agents: Dict[str, BaseAgent]) -> List[str]:
        return sorted(
            agent_ids,
            key=lambda aid: (available_agents[aid].order_priority, aid),
        )

    def route_task(
        self,
        user_prompt: str,
        available_agents: Dict[str, BaseAgent],
        history_context: str = "",
    ) -> Dict[str, object]:
        """Dynamically discovers registered agents and outputs a Pydantic-validated RoutingPlan."""
        if self.is_offline():
            return self._heuristic_route(user_prompt, available_agents, reason_prefix="Offline router")

        ordered_roster = self._sort_agents(list(available_agents.keys()), available_agents)
        roster_lines = []
        for aid in ordered_roster:
            ag = available_agents[aid]
            tool_str = f" [Tools: {', '.join(t.name for t in ag.tools)}]" if ag.tools else ""
            roster_lines.append(
                f'- "{aid}": {ag.name} ({ag.role}) — {ag.routing_hint}{tool_str}'
            )

        router_system = (
            "You are Admin, the Mission Control Dynamic Router. "
            "Evaluate the user's request and select ONLY the minimum required agents from the registry.\n\n"
            "Available agents:\n" + "\n".join(roster_lines) + "\n\n"
            "Routing guidelines:\n"
            '- General greetings, quick facts, or operational/status questions -> ["admin"]\n'
            '- Simple code/script/snippet request or follow-up edit -> ["developer"] or ["developer", "reviewer"]\n'
            '- Architecture, strategy, or system design question -> ["planner", "suggestor"]\n'
            '- Full production feature, multi-file app, or multi-component build -> ["planner", "suggestor", "developer", "reviewer"]\n'
            "- If specialized agents (e.g. summarizer, video_editor) exist in the registry and fit the task, include them.\n\n"
            "Respond with STRICT JSON ONLY (no markdown, no extra text):\n"
            '{"assigned_agents": ["agent_id"], "reasoning": "Short explanation of why these specific agents were chosen."}'
        )

        prompt_text = f"User request: {user_prompt}"
        if history_context:
            prompt_text = f"Recent Studio Context:\n{history_context}\n\n{prompt_text}"

        raw = self.call_llm(
            prompt_text,
            system_override=router_system,
            temperature_override=0.1,
            use_tools=False,
        )
        return self.parse_routing_response(raw, user_prompt, available_agents)

    def parse_routing_response(
        self,
        raw: str,
        user_prompt: str,
        available_agents: Dict[str, BaseAgent],
    ) -> Dict[str, object]:
        """Safely parses Admin's JSON routing decision via Pydantic RoutingPlan with fallback."""
        cleaned = raw.strip()
        fence_match = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", cleaned, re.IGNORECASE)
        if fence_match:
            cleaned = fence_match.group(1).strip()

        obj_match = re.search(r"\{[\s\S]*\}", cleaned)
        if obj_match:
            cleaned = obj_match.group(0)

        try:
            plan = RoutingPlan.model_validate(json.loads(cleaned))
            valid_unique = list(
                dict.fromkeys(
                    aid.strip().lower()
                    for aid in plan.assigned_agents
                    if aid.strip().lower() in available_agents
                )
            )
            if valid_unique:
                ordered = self._sort_agents(valid_unique, available_agents)
                if len(ordered) > 1 and "admin" in ordered:
                    ordered = [a for a in ordered if a != "admin"]
                return {
                    "assigned_agents": ordered,
                    "reasoning": plan.reasoning.strip(),
                }
        except Exception:
            pass

        return self._heuristic_route(user_prompt, available_agents, reason_prefix="Fallback router")

    @classmethod
    def _heuristic_route(
        cls,
        user_prompt: str,
        available_agents: Dict[str, BaseAgent],
        reason_prefix: str = "Fallback router",
    ) -> Dict[str, object]:
        lower = user_prompt.lower().strip()
        words = lower.split()

        if len(words) <= 5 and re.search(
            r"\b(hi|hello|hey|status|help|who are you|ping)\b", lower
        ):
            chosen = ["admin"]
            reason = f"{reason_prefix}: short operational/conversational query handled directly by Admin."
        elif any(k in lower for k in ["architecture", "design", "roadmap", "strategy", "plan", "spec"]) and not any(
            k in lower for k in ["build", "implement", "write", "code", "create", "script", "api", "app"]
        ):
            chosen = ["planner", "suggestor"]
            reason = f"{reason_prefix}: design/architecture question routed to Sophia and Alex."
        elif any(k in lower for k in ["full", "production", "feature", "application", "platform", "system", "end-to-end"]):
            chosen = ["planner", "suggestor", "developer", "reviewer"]
            reason = f"{reason_prefix}: full build requires planning, optimization, development, and QA."
        elif any(k in lower for k in ["script", "function", "snippet", "code", "fix", "debug", "python", "js", "sql", "api", "create", "write", "build"]):
            chosen = ["developer", "reviewer"]
            reason = f"{reason_prefix}: implementation request routed directly to Jack and Marcus for build + QA."
        else:
            chosen = ["planner", "developer", "reviewer"]
            reason = f"{reason_prefix}: general project task routed to Sophia, Jack, and Marcus."

        valid = [aid for aid in chosen if aid in available_agents]
        ordered = cls._sort_agents(valid, available_agents)
        return {
            "assigned_agents": ordered or ["admin"],
            "reasoning": reason,
        }
