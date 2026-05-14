from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.services.multimodal_analysis.evidence_only_provider import EvidenceOnlyProvider
from app.services.multimodal_analysis.schemas import AlertAnalysisContext, AlertAnalysisResult


def _context() -> AlertAnalysisContext:
    return AlertAnalysisContext(
        alert_id=7,
        camera_id=2,
        camera_name="Gate A",
        location="North entrance",
        alert_type="roi_intrusion",
        severity="high",
        rule_name="North gate restricted zone",
        rule_description="人员进入北门限制区域",
        rule_reason="track entered restricted polygon",
        object_type="person",
        track_id=41,
        identity_status="unauthorized",
        authorized_person_name=None,
        zone_name="Restricted Zone",
        dwell_time_seconds=9.5,
        line_crossing=None,
        trajectory_summary="track stayed inside zone for 9.5 seconds",
        frame_paths=["storage/frames/alert-7.jpg"],
        feedback_summary="2 false-positive labels in recent history",
        historical_false_positive_rate=0.2,
        created_at=datetime.now(timezone.utc),
    )


def test_evidence_only_provider_returns_traceable_schema() -> None:
    result = asyncio.run(EvidenceOnlyProvider().analyze_alert(_context(), []))

    assert isinstance(result, AlertAnalysisResult)
    assert result.mode == "evidence_only"
    assert result.status == "success"
    assert result.provider == "evidence_only"
    assert result.model == "deterministic-evidence-v1"
    assert 0 <= result.confidence <= 1
    assert "keyframe:alert-7.jpg" in result.evidence_used
    assert "rule" in result.evidence_used
    assert "trajectory" in result.evidence_used
    assert "identity" in result.evidence_used
    assert "unauthorized" in result.identity_assessment.lower()
