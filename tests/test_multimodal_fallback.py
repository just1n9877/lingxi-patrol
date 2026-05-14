from __future__ import annotations

from datetime import datetime, timezone

from app.services.multimodal_analysis.analyzer import build_fallback_result
from app.services.multimodal_analysis.schemas import AlertAnalysisContext, AlertAnalysisResult


def test_bad_model_output_falls_back_without_crashing() -> None:
    context = AlertAnalysisContext(
        alert_id=9,
        camera_id=None,
        camera_name=None,
        location=None,
        alert_type="line_crossing",
        severity="medium",
        rule_name="Line A",
        rule_description=None,
        rule_reason="track crossed from left to right",
        object_type="person",
        track_id=12,
        identity_status="unknown",
        frame_paths=["storage/frames/a.jpg"],
        created_at=datetime.now(timezone.utc),
    )

    result = build_fallback_result(
        context,
        provider="openai_compatible_vision",
        model="vision-test",
        error_message="model returned invalid JSON",
    )

    assert isinstance(result, AlertAnalysisResult)
    assert result.mode == "evidence_only"
    assert result.status == "fallback"
    assert result.provider == "evidence_only"
    assert result.model == "deterministic-evidence-v1"
    assert "invalid JSON" in (result.error_message or "")
    assert "keyframe:a.jpg" in result.evidence_used
