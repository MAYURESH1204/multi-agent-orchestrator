from typing import Dict, List, Optional
from agents.base import BaseAgent
from agents.planner import PlannerAgent
from agents.suggestor import SuggestorAgent
from agents.developer import DeveloperAgent
from agents.reviewer import ReviewerAgent
from agents.admin import AdminAgent

# Register any new agent subclasses (e.g., SummarizerAgent, VideoEditorAgent) here.
# AdminAgent and orchestrator.py discover them automatically via order_priority & routing_hint.
AGENTS: Dict[str, BaseAgent] = {
    "planner": PlannerAgent(),
    "suggestor": SuggestorAgent(),
    "developer": DeveloperAgent(),
    "reviewer": ReviewerAgent(),
    "admin": AdminAgent(),
}

PIPELINE_ORDER: List[str] = sorted(
    AGENTS.keys(), key=lambda aid: (AGENTS[aid].order_priority, aid)
)

MENTION_ALIASES: Dict[str, str] = {}
for _aid, _agent in AGENTS.items():
    MENTION_ALIASES[_aid.lower()] = _aid
    for _alias in _agent.mention_aliases:
        MENTION_ALIASES[_alias.lower()] = _aid


def get_agent(agent_id: str) -> Optional[BaseAgent]:
    return AGENTS.get(agent_id)


def list_agents() -> Dict[str, BaseAgent]:
    return dict(AGENTS)


__all__ = [
    "BaseAgent",
    "PlannerAgent",
    "SuggestorAgent",
    "DeveloperAgent",
    "ReviewerAgent",
    "AdminAgent",
    "PIPELINE_ORDER",
    "AGENTS",
    "MENTION_ALIASES",
    "get_agent",
    "list_agents",
]
