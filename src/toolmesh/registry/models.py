from typing import Any, Literal

from pydantic import BaseModel

RiskLevel = Literal["read", "write", "destructive"]
PolicyEffect = Literal["allow", "deny", "needs_approval"]
PolicyTargetType = Literal["tool", "risk_level"]


class ServerRecord(BaseModel):
    id: str
    name: str
    description: str
    transport: str
    module_path: str
    enabled: bool
    created_at: str


class ToolRecord(BaseModel):
    id: str
    server_id: str
    name: str
    description: str
    input_schema: dict[str, Any]
    risk_level: RiskLevel
    enabled: bool
    created_at: str


class PolicyRecord(BaseModel):
    id: int
    target_type: PolicyTargetType
    target_value: str
    effect: PolicyEffect
    rate_limit_per_min: int | None
    description: str
    created_at: str


class ToolSearchHit(BaseModel):
    score: float
    tool: ToolRecord
