from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SEV = {"low": 1, "medium": 2, "high": 3, "critical": 4}
Sev = Literal["low", "medium", "high", "critical"]
Dec = Literal["PASS", "VIOLATION", "NEEDS_REVIEW"]


class Turn(BaseModel):
    role: Literal["agent", "customer"]
    text: str


class Act(BaseModel):
    """Structured agent action. `at` = index of the turn it happens after."""
    name: str
    args: dict[str, Any] = Field(default_factory=dict)
    at: int = 0


class Call(BaseModel):
    id: str
    turns: list[Turn]
    acts: list[Act] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)  # ground truth, eval only


class Finding(BaseModel):
    pid: str
    sev: Sev
    ev: str  # evidence, always a substring of the redacted call view
    why: str = ""
    conf: float = 1.0
    src: Literal["rule", "llm"]


class Verdict(BaseModel):
    cid: str
    decision: Dec
    finds: list[Finding]
    pver: str
    mode: Literal["rules", "llm"]
    notes: list[str] = Field(default_factory=list)