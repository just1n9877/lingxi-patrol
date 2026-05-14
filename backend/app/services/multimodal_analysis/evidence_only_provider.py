from __future__ import annotations

from pathlib import Path

from app.services.multimodal_analysis.provider_base import VisionAnalysisProvider
from app.services.multimodal_analysis.schemas import AlertAnalysisContext, AlertAnalysisResult


def _filename(path: str) -> str:
    return Path(path.replace("\\", "/")).name


def _severity_confidence(severity: str, has_rule: bool, has_trajectory: bool, fp_rate: float | None) -> float:
    base = {
        "critical": 0.78,
        "high": 0.72,
        "warning": 0.62,
        "medium": 0.56,
        "low": 0.42,
        "info": 0.36,
    }.get(severity.lower(), 0.5)
    if has_rule:
        base += 0.08
    if has_trajectory:
        base += 0.06
    if fp_rate is not None and fp_rate >= 0.4:
        base -= 0.12
    return max(0.0, min(1.0, base))


def build_evidence_result(
    context: AlertAnalysisContext,
    *,
    status: str = "success",
    error_message: str | None = None,
) -> AlertAnalysisResult:
    evidence_used: list[str] = []
    for frame_path in context.frame_paths:
        if frame_path:
            evidence_used.append(f"keyframe:{_filename(frame_path)}")
    if context.rule_name or context.rule_reason:
        evidence_used.append("rule")
    if context.trajectory_summary or context.dwell_time_seconds is not None or context.line_crossing:
        evidence_used.append("trajectory")
    if context.identity_status and context.identity_status != "unknown":
        evidence_used.append("identity")
    if context.feedback_summary or context.historical_false_positive_rate is not None:
        evidence_used.append("feedback")
    if not evidence_used:
        evidence_used.append("alert_metadata")

    camera = context.camera_name or f"camera {context.camera_id}" if context.camera_id else "unknown camera"
    scene_summary = (
        f"Evidence-only analysis for alert #{context.alert_id} on {camera}. "
        f"Alert type is {context.alert_type}, severity is {context.severity}."
    )
    visual_risk = (
        "No vision-capable model participated. The keyframe path is retained as evidence, "
        "but image pixels were not interpreted by an external model."
    )
    rule_evidence = context.rule_reason or context.rule_description or context.rule_name or "No rule details were available."
    if context.zone_name:
        rule_evidence += f" Zone: {context.zone_name}."
    identity = context.identity_status or "unknown"
    if context.authorized_person_name:
        identity += f" ({context.authorized_person_name})"
    trajectory_parts: list[str] = []
    if context.trajectory_summary:
        trajectory_parts.append(context.trajectory_summary)
    if context.dwell_time_seconds is not None:
        trajectory_parts.append(f"dwell_time_seconds={context.dwell_time_seconds:g}")
    if context.line_crossing:
        trajectory_parts.append(f"line_crossing={context.line_crossing}")
    trajectory = "; ".join(trajectory_parts) if trajectory_parts else "No trajectory summary was available."
    if context.historical_false_positive_rate is None:
        fp_risk = context.feedback_summary or "No historical feedback signal was available."
    else:
        fp_risk = f"Historical false-positive rate is {context.historical_false_positive_rate:.0%}."
        if context.feedback_summary:
            fp_risk += f" {context.feedback_summary}"
    recommended = (
        "Review keyframe and trajectory evidence, confirm identity authorization, "
        "then mark feedback as true alert or false positive."
    )

    return AlertAnalysisResult(
        mode="evidence_only",
        provider="evidence_only",
        model="deterministic-evidence-v1",
        status=status,  # type: ignore[arg-type]
        scene_summary=scene_summary,
        visual_risk_assessment=visual_risk,
        rule_evidence=rule_evidence,
        identity_assessment=identity,
        trajectory_assessment=trajectory,
        false_positive_risk=fp_risk,
        recommended_action=recommended,
        confidence=_severity_confidence(
            context.severity,
            has_rule="rule" in evidence_used,
            has_trajectory="trajectory" in evidence_used,
            fp_rate=context.historical_false_positive_rate,
        ),
        evidence_used=evidence_used,
        error_message=error_message,
    )


class EvidenceOnlyProvider(VisionAnalysisProvider):
    name = "evidence_only"
    supports_images = False

    async def analyze_alert(
        self,
        alert_context: AlertAnalysisContext,
        image_paths: list[str],
    ) -> AlertAnalysisResult:
        return build_evidence_result(alert_context)
