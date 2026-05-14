from __future__ import annotations

import asyncio
import logging
import threading
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import (
    Alert,
    AlertAIAnalysis,
    Camera,
    Feedback,
    FeedbackLabel,
    Person,
    SceneRule,
    TrackIdentity,
    TrajectorySummary,
)
from app.services.multimodal_analysis.ark_vision_provider import ArkVisionProvider
from app.services.multimodal_analysis.evidence_only_provider import EvidenceOnlyProvider, build_evidence_result
from app.services.multimodal_analysis.openai_compatible_vision_provider import OpenAICompatibleVisionProvider
from app.services.multimodal_analysis.provider_base import ProviderAnalysisError, VisionAnalysisProvider
from app.services.multimodal_analysis.schemas import AlertAnalysisContext, AlertAnalysisResult

logger = logging.getLogger(__name__)
_running_alert_ids: set[int] = set()
_running_lock = threading.Lock()
_RECENT_SECONDS = 5


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _latest_analysis(db: Session, alert_id: int) -> AlertAIAnalysis | None:
    return (
        db.query(AlertAIAnalysis)
        .filter(AlertAIAnalysis.alert_id == alert_id)
        .order_by(AlertAIAnalysis.created_at.desc(), AlertAIAnalysis.id.desc())
        .first()
    )


def _analysis_is_recent(row: AlertAIAnalysis | None) -> bool:
    if row is None or row.created_at is None:
        return False
    created = row.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - created).total_seconds() < _RECENT_SECONDS


def _trajectory_text(summary: TrajectorySummary | None) -> str | None:
    if summary is None or not summary.features_json:
        return None
    f = summary.features_json
    parts = []
    if f.get("total_displacement_px") is not None:
        parts.append(f"total_displacement_px={f.get('total_displacement_px')}")
    if f.get("avg_speed_px_per_s") is not None:
        parts.append(f"avg_speed_px_per_s={f.get('avg_speed_px_per_s')}")
    if f.get("reversal_count") is not None:
        parts.append(f"reversal_count={f.get('reversal_count')}")
    if f.get("roi_dwell_frames") is not None:
        parts.append(f"roi_dwell_frames={f.get('roi_dwell_frames')}")
    if summary.ml_scores_json:
        policy = _as_dict(summary.ml_scores_json.get("policy"))
        if policy.get("combined_risk_01") is not None:
            parts.append(f"combined_risk_01={policy.get('combined_risk_01')}")
    return "; ".join(parts) if parts else None


def _feedback_context(db: Session, alert_id: int) -> tuple[str | None, float | None]:
    rows = db.query(Feedback).order_by(Feedback.created_at.desc()).limit(50).all()
    if not rows:
        return None, None
    false_count = sum(1 for row in rows if row.label == FeedbackLabel.false_positive)
    labels_for_alert = [row.label.value for row in rows if row.alert_id == alert_id]
    summary = None
    if labels_for_alert:
        summary = "Current alert feedback: " + ", ".join(labels_for_alert[:5])
    return summary, false_count / len(rows)


def build_alert_context(db: Session, alert: Alert) -> AlertAnalysisContext:
    camera = db.query(Camera).filter(Camera.id == alert.camera_id).first() if alert.camera_id else None
    rule = db.query(SceneRule).filter(SceneRule.id == alert.rule_id).first() if alert.rule_id else None
    summary = None
    if alert.job_id is not None and alert.track_id is not None:
        summary = (
            db.query(TrajectorySummary)
            .filter(TrajectorySummary.job_id == alert.job_id, TrajectorySummary.track_id == alert.track_id)
            .first()
        )
    identity = None
    if alert.track_id is not None:
        q = db.query(TrackIdentity).filter(TrackIdentity.track_id == alert.track_id)
        if alert.job_id is not None:
            q = q.filter(TrackIdentity.job_id == alert.job_id)
        if alert.camera_id is not None:
            q = q.filter(TrackIdentity.camera_id == alert.camera_id)
        identity = q.order_by(TrackIdentity.last_seen_at.desc()).first()

    person_name = None
    if identity and identity.person_id:
        person = db.query(Person).filter(Person.id == identity.person_id).first()
        person_name = person.name if person else None

    reason_json = _as_dict(alert.reason_json)
    feedback_summary, fp_rate = _feedback_context(db, alert.id)
    frame_paths = [alert.keyframe_path] if alert.keyframe_path else []
    rule_name = rule.name if rule else reason_json.get("rule_name")
    rule_description = None
    if rule:
        rule_description = f"type={rule.rule_type}; risk_level={rule.risk_level}"
    identity_status = "unknown"
    if identity:
        identity_status = f"{identity.identity_status}/{identity.authorization_status}"

    return AlertAnalysisContext(
        alert_id=alert.id,
        camera_id=alert.camera_id,
        camera_name=camera.name if camera else None,
        location=camera.location if camera else None,
        alert_type=alert.alert_type,
        severity=alert.level,
        rule_name=rule_name,
        rule_description=rule_description,
        rule_reason=alert.reason or str(reason_json.get("reason") or ""),
        object_type=str(reason_json.get("object_type") or "person"),
        track_id=alert.track_id,
        identity_status=identity_status,
        authorized_person_name=person_name,
        zone_name=reason_json.get("zone_name") or reason_json.get("zone"),
        dwell_time_seconds=reason_json.get("dwell_time_seconds") or reason_json.get("dwell_seconds"),
        line_crossing=reason_json.get("line_crossing") or reason_json.get("direction"),
        trajectory_summary=_trajectory_text(summary),
        frame_paths=frame_paths,
        feedback_summary=feedback_summary,
        historical_false_positive_rate=fp_rate,
        created_at=alert.triggered_at,
    )


def build_fallback_result(
    context: AlertAnalysisContext,
    *,
    provider: str,
    model: str,
    error_message: str,
) -> AlertAnalysisResult:
    safe_message = error_message.replace(settings.ark_api_key, "***") if settings.ark_api_key else error_message
    if settings.openai_compatible_api_key:
        safe_message = safe_message.replace(settings.openai_compatible_api_key, "***")
    result = build_evidence_result(
        context,
        status="fallback",
        error_message=f"{provider}/{model}: {safe_message}",
    )
    return result


def _select_provider() -> VisionAnalysisProvider | None:
    if not settings.multimodal_enable or settings.ai_analysis_mode in {"evidence_only", "off", "disabled"}:
        return None
    provider_hint = (settings.ai_provider or settings.ai_analysis_mode or "auto").lower()
    ark = ArkVisionProvider()
    openai = OpenAICompatibleVisionProvider()
    if provider_hint in {"ark", "doubao", "volcengine", "ark_vision"}:
        return ark if ark.configured else None
    if provider_hint in {"openai", "openai_compatible", "openai_compatible_vision"}:
        return openai if openai.configured else None
    if ark.configured:
        return ark
    if openai.configured:
        return openai
    return None


def get_provider_status() -> dict[str, object]:
    ark_configured = bool(settings.ark_api_key and settings.ark_vision_model)
    openai_configured = bool(
        settings.openai_compatible_api_key
        and settings.openai_compatible_base_url
        and settings.openai_compatible_vision_model
    )
    if not settings.multimodal_enable or settings.ai_analysis_mode in {"evidence_only", "off", "disabled"}:
        active_mode = "evidence_only"
    elif ark_configured or openai_configured:
        active_mode = "auto_multimodal"
    elif settings.deepseek_api_key:
        active_mode = "llm_text_only_available"
    else:
        active_mode = "evidence_only"
    return {
        "evidence_only_available": True,
        "ark_vision_configured": ark_configured,
        "openai_compatible_vision_configured": openai_configured,
        "deepseek_text_configured": bool(settings.deepseek_api_key),
        "active_mode": active_mode,
    }


def _persist_result(db: Session, alert_id: int, result: AlertAnalysisResult) -> AlertAIAnalysis:
    row = AlertAIAnalysis(
        alert_id=alert_id,
        mode=result.mode,
        provider=result.provider,
        model=result.model,
        status=result.status,
        scene_summary=result.scene_summary,
        visual_risk_assessment=result.visual_risk_assessment,
        rule_evidence=result.rule_evidence,
        identity_assessment=result.identity_assessment,
        trajectory_assessment=result.trajectory_assessment,
        false_positive_risk=result.false_positive_risk,
        recommended_action=result.recommended_action,
        confidence=result.confidence,
        evidence_used_json=result.evidence_used,
        raw_model_output=result.raw_model_output,
        error_message=result.error_message,
        created_at=result.created_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


async def run_alert_analysis(db: Session, alert_id: int, *, force: bool = False) -> AlertAIAnalysis:
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if alert is None:
        raise LookupError("Alert not found")
    latest = _latest_analysis(db, alert_id)
    if not force and _analysis_is_recent(latest):
        return latest

    with _running_lock:
        if alert_id in _running_alert_ids:
            latest = _latest_analysis(db, alert_id)
            if latest is not None:
                return latest
            raise RuntimeError("analysis already running")
        _running_alert_ids.add(alert_id)
    try:
        latest = _latest_analysis(db, alert_id)
        if not force and _analysis_is_recent(latest):
            return latest
        context = build_alert_context(db, alert)
        provider = _select_provider()
        if provider is None:
            result = await EvidenceOnlyProvider().analyze_alert(context, context.frame_paths)
        else:
            try:
                result = await provider.analyze_alert(context, context.frame_paths)
            except ProviderAnalysisError as exc:
                result = build_fallback_result(
                    context,
                    provider=provider.name,
                    model=getattr(provider, "model", ""),
                    error_message=str(exc),
                )
        return _persist_result(db, alert.id, result)
    finally:
        with _running_lock:
            _running_alert_ids.discard(alert_id)


def schedule_alert_analysis(alert_id: int) -> None:
    def _worker() -> None:
        db = SessionLocal()
        try:
            asyncio.run(run_alert_analysis(db, alert_id))
        except Exception as exc:  # noqa: BLE001 - background task must not break alert write path
            logger.warning("Background alert analysis failed for alert %s: %s", alert_id, exc.__class__.__name__)
        finally:
            db.close()

    thread = threading.Thread(target=_worker, name=f"alert-ai-analysis-{alert_id}", daemon=True)
    thread.start()
