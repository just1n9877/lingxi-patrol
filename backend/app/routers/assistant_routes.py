import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deepseek_client import DeepSeekError, chat_with_llm, is_llm_configured
from app.deps import get_current_user
from app.models import Alert, AssistantMessage, Camera, Feedback, FeedbackLabel, SceneRule, User
from app.schemas import AssistantRequest, AssistantResponse
from app.security_agent import (
    build_rule_draft,
    create_rule_from_draft,
    dt,
    is_confirm_rule_message,
    latest_rule_draft,
    local_agent_answer,
    store_rule_draft,
    summarize_rule_draft,
)

router = APIRouter()
logger = logging.getLogger(__name__)


def _assistant_context(db: Session) -> dict:
    cameras = db.query(Camera).order_by(Camera.id.asc()).all()
    active_cameras = [c for c in cameras if c.is_active]
    enabled_rules = (
        db.query(SceneRule)
        .filter(SceneRule.is_enabled.is_(True))
        .order_by(SceneRule.id.asc())
        .limit(10)
        .all()
    )
    recent_alerts = db.query(Alert).order_by(Alert.triggered_at.desc()).limit(5).all()
    alerts_total = db.query(Alert).count()
    pending_alerts = db.query(Alert).filter(Alert.is_confirmed.is_(False)).count()
    critical_alerts = db.query(Alert).filter(Alert.level.in_(["critical", "high"])).count()
    feedback_total = db.query(Feedback).count()
    false_positive = db.query(Feedback).filter(Feedback.label == FeedbackLabel.false_positive).count()

    return {
        "agent": {
            "name": "Security Operations Agent",
            "capabilities": ["告警研判", "规则配置草案与确认写入", "巡防日报/周报"],
            "rule_write_policy": "用户确认后才能写入数据库",
        },
        "summary": {
            "alerts_total": alerts_total,
            "pending_alerts": pending_alerts,
            "critical_or_high_alerts": critical_alerts,
            "cameras_total": len(cameras),
            "active_cameras": len(active_cameras),
            "enabled_rules": db.query(SceneRule).filter(SceneRule.is_enabled.is_(True)).count(),
            "feedback_total": feedback_total,
            "false_positive_feedback": false_positive,
        },
        "active_cameras_sample": [
            {
                "id": camera.id,
                "name": camera.name,
                "location": camera.location,
                "risk_level": camera.risk_level,
                "has_rtsp_url": bool(camera.rtsp_url),
            }
            for camera in active_cameras[:8]
        ],
        "enabled_rules_sample": [
            {
                "id": rule.id,
                "name": rule.name,
                "rule_type": rule.rule_type,
                "camera_id": rule.camera_id,
                "risk_level": rule.risk_level,
                "schedule_json": rule.schedule_json,
            }
            for rule in enabled_rules
        ],
        "recent_alerts": [
            {
                "id": alert.id,
                "level": alert.level,
                "alert_type": alert.alert_type,
                "camera_id": alert.camera_id,
                "track_id": alert.track_id,
                "keyframe_path": alert.keyframe_path,
                "is_confirmed": alert.is_confirmed,
                "triggered_at": dt(alert.triggered_at),
                "reason": alert.reason,
                "reason_json": alert.reason_json,
            }
            for alert in recent_alerts
        ],
    }


def _latest_draft_for_user(db: Session, user_id: int) -> dict | None:
    rows = (
        db.query(AssistantMessage)
        .filter(AssistantMessage.user_id == user_id, AssistantMessage.role == "assistant")
        .order_by(AssistantMessage.created_at.desc(), AssistantMessage.id.desc())
        .limit(5)
        .all()
    )
    for row in rows:
        draft = latest_rule_draft(row.content)
        if draft is not None:
            return draft
    return None


def _save_assistant_message(db: Session, user_id: int, answer: str, draft: dict | None = None) -> None:
    db.add(
        AssistantMessage(
            user_id=user_id,
            role="assistant",
            content=store_rule_draft(answer, draft),
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()


@router.post("/chat", response_model=AssistantResponse)
def chat(
    body: AssistantRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AssistantResponse:
    db.add(AssistantMessage(user_id=user.id, role="user", content=body.message))
    db.commit()

    if is_confirm_rule_message(body.message):
        draft = _latest_draft_for_user(db, user.id)
        if draft is not None:
            rule = create_rule_from_draft(draft, db)
            answer = (
                f"已确认并启用规则「{rule.name}」。类型：{rule.rule_type}，风险等级：{rule.risk_level}/5，"
                f"停留阈值：{rule.dwell_threshold_sec:g} 秒。后续告警会按该规则进入研判链路。"
            )
            _save_assistant_message(db, user.id, answer)
            return AssistantResponse(answer=answer, suggestions=["打开场景规则", "查看告警中心", "继续创建规则"], source="security_agent_action")

    draft, missing = build_rule_draft(body.message, db)
    if missing:
        answer = "规则配置 Agent 可以处理，但需要先补充：" + "、".join(missing) + "。"
        _save_assistant_message(db, user.id, answer)
        return AssistantResponse(answer=answer, suggestions=["补充摄像头", "选择规则类型", "打开规则页面"], source="security_agent_rule_draft")
    if draft is not None:
        answer = summarize_rule_draft(draft)
        _save_assistant_message(db, user.id, answer, draft)
        return AssistantResponse(answer=answer, suggestions=["确认创建规则", "修改草案", "打开规则页面"], source="security_agent_rule_draft")

    fallback_answer, suggestions = local_agent_answer(body.message, db)
    answer = fallback_answer
    source = "local_security_agent_no_llm_key"

    if is_llm_configured():
        try:
            answer, llm_suggestions, provider = chat_with_llm(body.message, _assistant_context(db))
            suggestions = llm_suggestions or suggestions
            source = provider
        except DeepSeekError as exc:
            logger.warning("Security agent LLM fallback: %s", exc)
            source = "local_security_agent_llm_error"
            answer = fallback_answer

    _save_assistant_message(db, user.id, answer)
    return AssistantResponse(answer=answer, suggestions=suggestions, source=source)
