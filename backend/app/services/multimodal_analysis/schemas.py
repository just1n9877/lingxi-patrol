from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AnalysisMode = Literal["multimodal", "evidence_only", "llm_text_only"]
AnalysisStatus = Literal["success", "fallback", "failed"]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AlertAnalysisContext(BaseModel):
    alert_id: int
    camera_id: int | None = None
    camera_name: str | None = None
    location: str | None = None
    alert_type: str
    severity: str
    rule_name: str | None = None
    rule_description: str | None = None
    rule_reason: str | None = None
    object_type: str | None = None
    track_id: int | None = None
    identity_status: str = "unknown"
    authorized_person_name: str | None = None
    zone_name: str | None = None
    dwell_time_seconds: float | None = None
    line_crossing: str | None = None
    trajectory_summary: str | None = None
    frame_paths: list[str] = Field(default_factory=list)
    feedback_summary: str | None = None
    historical_false_positive_rate: float | None = None
    created_at: datetime

    model_config = ConfigDict(extra="forbid")


class AlertAnalysisResult(BaseModel):
    mode: AnalysisMode
    provider: str
    model: str
    status: AnalysisStatus
    scene_summary: str
    visual_risk_assessment: str
    rule_evidence: str
    identity_assessment: str
    trajectory_assessment: str
    false_positive_risk: str
    recommended_action: str
    confidence: float = Field(default=0.0)
    evidence_used: list[str] = Field(default_factory=list)
    raw_model_output: str | None = None
    error_message: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    model_config = ConfigDict(extra="ignore")

    @field_validator("confidence", mode="before")
    @classmethod
    def clamp_confidence(cls, value: Any) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return 0.0
        if number < 0:
            return 0.0
        if number > 1:
            return 1.0
        return number
