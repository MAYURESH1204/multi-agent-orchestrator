from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class RoutingPlan(BaseModel):
    """Structured routing decision emitted by AdminAgent."""

    assigned_agents: List[str] = Field(
        ...,
        min_length=1,
        description="Ordered list of agent_ids selected to handle the request.",
    )
    reasoning: str = Field(
        ...,
        min_length=1,
        description="Short explanation of why these specific agents were chosen.",
    )


class QAVerdict(BaseModel):
    """Structured QA gatekeeper verdict emitted by ReviewerAgent."""

    status: Literal["APPROVED", "REJECTED"]
    issues: List[str] = Field(default_factory=list)
    severity: Literal["low", "medium", "high"] = "low"
    revised_code: Optional[str] = None
