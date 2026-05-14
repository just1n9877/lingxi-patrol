from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import cast
from sqlalchemy.orm import Session
from sqlalchemy.types import Date

from app.models import Alert, Camera, Feedback, FeedbackLabel, SceneRule, TrajectorySummary

RULE_DRAFT_PREFIX = "[security_agent_rule_draft]"

_RULE_TYPE_KEYWORDS = {
    "door": ["门", "入口", "出口", "门口", "进入"],
    "area": ["区域", "禁区", "危险区", "闯入", "停留"],
    "line_crossing": ["越线", "边界", "跨线", "警戒线"],
    "direction": ["方向", "逆行", "单向"],
    "object_proximity": ["靠近", "敏感点", "配电箱", "服务器柜"],
}

_DEFAULT_GEOMETRY = {
    "area": {"points": [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]]},
    "line_crossing": {"points": [[0.2, 0.5], [0.8, 0.5]]},
    "door": {"points": [[0.4, 0.35], [0.6, 0.35], [0.6, 0.65], [0.4, 0.65]], "forbidden_direction": "outside_to_inside"},
    "direction": {"allowed_direction": "left_to_right", "points": [[0.2, 0.5], [0.8, 0.5]]},
    "object_proximity": {"point": [0.5, 0.5], "radius": 0.08},
}


def dt(value: object) -> str | None:
    return value.isoformat() if hasattr(value, "isoformat") else None


def latest_rule_draft(content: str | None) -> dict[str, Any] | None:
    if not content or not content.startswith(RULE_DRAFT_PREFIX):
        return None
    first_line = content.splitlines()[0]
    raw = first_line.removeprefix(RULE_DRAFT_PREFIX)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def store_rule_draft(answer: str, draft: dict[str, Any] | None = None) -> str:
    if draft is None:
        return answer
    return RULE_DRAFT_PREFIX + json.dumps(draft, ensure_ascii=False, separators=(",", ":")) + "\n" + answer


def is_confirm_rule_message(message: str) -> bool:
    text = message.strip()
    return "确认" in text and any(word in text for word in ["创建", "写入", "启用", "执行", "规则"])


def looks_like_rule_request(message: str) -> bool:
    text = message.strip()
    if "规则" in text and any(word in text for word in ["添加", "新建", "创建", "增加", "配置", "帮我加"]):
        return True
    return any(word in text for word in ["报警", "告警"]) and any(word in text for word in ["进入", "闯入", "越线", "禁区", "门"])


def detect_rule_type(message: str) -> str | None:
    for rule_type, keywords in _RULE_TYPE_KEYWORDS.items():
        if any(keyword in message for keyword in keywords):
            return rule_type
    return None


def extract_int(message: str, patterns: list[str], default: int) -> int:
    for pattern in patterns:
        match = re.search(pattern, message)
        if match:
            return int(match.group(1))
    return default


def match_camera(message: str, db: Session) -> Camera | None:
    id_match = re.search(r"(?:摄像头|相机|camera)\s*#?\s*(\d+)", message, flags=re.IGNORECASE)
    if id_match:
        camera = db.query(Camera).filter(Camera.id == int(id_match.group(1))).first()
        if camera is not None:
            return camera

    cameras = db.query(Camera).order_by(Camera.id.asc()).all()
    for camera in cameras:
        if camera.name and camera.name in message:
            return camera
        if camera.location and camera.location in message:
            return camera
    for camera in cameras:
        for token in ["东门", "西门", "南门", "北门", "入口", "大厅", "周界"]:
            if token in message and ((camera.name and token in camera.name) or (camera.location and token in camera.location)):
                return camera
    return None


def build_rule_draft(message: str, db: Session) -> tuple[dict[str, Any] | None, list[str]]:
    if not looks_like_rule_request(message):
        return None, []

    rule_type = detect_rule_type(message)
    camera = match_camera(message, db)
    offline = any(word in message for word in ["离线", "不绑定摄像头", "不绑定"])
    missing: list[str] = []
    if rule_type is None:
        missing.append("规则类型（区域、越线、门口、方向或敏感点）")
    if camera is None and not offline:
        missing.append("绑定摄像头（可说摄像头编号、名称或点位）")
    if missing:
        return None, missing

    assert rule_type is not None
    risk_level = min(max(extract_int(message, [r"风险等级\s*(\d)", r"风险\s*(\d)"], 4), 1), 5)
    dwell_threshold = float(extract_int(message, [r"停留阈值\s*(\d+)", r"停留\s*(\d+)\s*秒", r"(\d+)\s*秒"], 8))
    name_match = re.search(r"[“\"']([^“\"']{2,40})[”\"']", message)
    name = name_match.group(1) if name_match else f"{camera.name if camera else '离线任务'}{rule_type}规则"
    schedule = {"authorized_windows": [{"start": "06:00", "end": "22:00"}]}
    if any(word in message for word in ["晚上10点", "晚上 10 点", "22点", "22 点"]):
        schedule = {"authorized_windows": [{"start": "06:00", "end": "22:00"}], "alarm_after": "22:00"}

    return {
        "camera_id": camera.id if camera else None,
        "camera_name": camera.name if camera else None,
        "name": name,
        "rule_type": rule_type,
        "geometry": _DEFAULT_GEOMETRY[rule_type],
        "risk_level": risk_level,
        "is_enabled": True,
        "schedule_json": schedule,
        "allowed_direction": "left_to_right" if rule_type == "direction" else None,
        "dwell_threshold_sec": dwell_threshold,
        "config_json": {"created_from": "security_agent", "source_message": message[:500]},
    }, []


def create_rule_from_draft(draft: dict[str, Any], db: Session) -> SceneRule:
    rule = SceneRule(
        camera_id=draft.get("camera_id"),
        name=str(draft["name"]),
        rule_type=str(draft["rule_type"]),
        geometry=draft["geometry"],
        risk_level=int(draft["risk_level"]),
        is_enabled=bool(draft.get("is_enabled", True)),
        schedule_json=draft.get("schedule_json"),
        allowed_direction=draft.get("allowed_direction"),
        dwell_threshold_sec=float(draft.get("dwell_threshold_sec", 8.0)),
        config_json=draft.get("config_json"),
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def summarize_rule_draft(draft: dict[str, Any]) -> str:
    camera = draft.get("camera_name") or f"摄像头 ID {draft.get('camera_id')}" if draft.get("camera_id") else "离线任务"
    schedule = draft.get("schedule_json") or {}
    alarm_after = schedule.get("alarm_after")
    schedule_text = f"{alarm_after} 后触发告警" if alarm_after else "按授权时段判断"
    return (
        "规则配置 Agent 已生成草案，暂未写入数据库：\n"
        f"- 名称：{draft['name']}\n"
        f"- 点位：{camera}\n"
        f"- 类型：{draft['rule_type']}\n"
        f"- 风险等级：{draft['risk_level']}/5\n"
        f"- 停留阈值：{draft['dwell_threshold_sec']:g} 秒\n"
        f"- 时间策略：{schedule_text}\n\n"
        "确认无误后，请回复：确认创建规则。"
    )


def _trajectory_summary(db: Session, alert: Alert) -> TrajectorySummary | None:
    if alert.job_id is None or alert.track_id is None:
        return None
    return (
        db.query(TrajectorySummary)
        .filter(TrajectorySummary.job_id == alert.job_id, TrajectorySummary.track_id == alert.track_id)
        .first()
    )


def _feedback(db: Session, alert_id: int) -> Feedback | None:
    return db.query(Feedback).filter(Feedback.alert_id == alert_id).order_by(Feedback.updated_at.desc()).first()


def alert_agent_analysis(db: Session, alert: Alert, summary: TrajectorySummary | None = None) -> dict[str, Any]:
    summary = summary or _trajectory_summary(db, alert)
    camera = db.query(Camera).filter(Camera.id == alert.camera_id).first() if alert.camera_id else None
    rule = db.query(SceneRule).filter(SceneRule.id == alert.rule_id).first() if alert.rule_id else None
    feedback = _feedback(db, alert.id)
    features = summary.features_json if summary and summary.features_json else {}
    ml_scores = summary.ml_scores_json if summary and summary.ml_scores_json else {}

    high_risk = alert.level in {"critical", "high"} or (rule is not None and rule.risk_level >= 4)
    reasons = [alert.reason or f"触发 {alert.alert_type}"]
    if rule is not None:
        reasons.append(f"命中规则「{rule.name}」({rule.rule_type})，规则风险等级 {rule.risk_level}/5")
    if features:
        dwell = features.get("roi_dwell_frames")
        reversal = features.get("reversal_count")
        speed = features.get("avg_speed_px_per_s")
        reasons.append(f"轨迹特征：停留帧 {dwell if dwell is not None else '未知'}，折返 {reversal if reversal is not None else '未知'} 次，均速 {speed if speed is not None else '未知'}")
    if alert.reason_json:
        reasons.append("规则原因：" + json.dumps(alert.reason_json, ensure_ascii=False))

    visual = "关键帧未存证，当前研判基于规则、轨迹和结构化告警上下文。"
    if alert.keyframe_path:
        visual = f"关键帧已存证：{alert.keyframe_path}；系统检测到轨迹 #{alert.track_id or '未知'} 相关目标。"

    false_positive = "中等"
    if feedback and feedback.label == FeedbackLabel.false_positive:
        false_positive = "较高（已有人工误报反馈）"
    elif alert.level in {"critical", "high"}:
        false_positive = "较低"
    elif features and not features.get("reversal_count") and not features.get("roi_dwell_frames"):
        false_positive = "中高"

    action = "优先查看关键帧和实时画面，通知最近巡逻人员到场确认。"
    if not high_risk:
        action = "先在告警中心复核关键帧与轨迹；无法确认时标记为暂不确定并继续观察。"
    if feedback and feedback.label == FeedbackLabel.true_alert:
        action = "该告警已被标记为真实告警，建议补充处置记录并检查同点位后续告警。"

    return {
        "title": "Security Operations Agent 研判",
        "is_high_risk": high_risk,
        "risk_label": "高危" if high_risk else "需复核",
        "what_happened": visual,
        "why_triggered": "；".join(reasons),
        "false_positive_risk": false_positive,
        "recommended_action": action,
        "evidence": {
            "camera": camera.name if camera else None,
            "keyframe_path": alert.keyframe_path,
            "track_id": alert.track_id,
            "ml_scores": ml_scores,
        },
    }


def operations_report(db: Session, days: int = 1) -> str:
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
    alerts = db.query(Alert).filter(cast(Alert.triggered_at, Date) >= start).all()
    high = [a for a in alerts if a.level in {"critical", "high"}]
    pending = [a for a in alerts if not a.is_confirmed]
    cameras = db.query(Camera).order_by(Camera.id.asc()).all()
    active_cameras = [c for c in cameras if c.is_active]
    feedback_total = db.query(Feedback).count()
    fp = db.query(Feedback).filter(Feedback.label == FeedbackLabel.false_positive).count()
    fp_text = "暂无反馈样本" if feedback_total == 0 else f"{fp}/{feedback_total}（约 {fp / feedback_total:.0%}）"
    title = "今日巡防日报" if days == 1 else "近 7 日巡防周报"
    return (
        f"{title}\n"
        f"统计窗口：{start.isoformat()} 至 {today.isoformat()}\n"
        f"告警概况：共 {len(alerts)} 条，高危/严重 {len(high)} 条，待确认 {len(pending)} 条。\n"
        f"摄像头状态：登记 {len(cameras)} 个，启用 {len(active_cameras)} 个。\n"
        f"误报反馈：{fp_text}。\n"
        "处置建议：优先复核高危告警的关键帧、轨迹和规则原因；对误报样本补充反馈，进入系统设置查看阈值是否已收紧。"
    )


def local_agent_answer(message: str, db: Session) -> tuple[str, list[str]]:
    text = message.lower()
    if any(k in text for k in ["周报", "近7日", "近 7 日"]):
        return operations_report(db, 7), ["打开数据分析", "查看误报反馈", "导出周报"]
    if any(k in text for k in ["日报", "今日报告", "巡防报告", "报告"]):
        return operations_report(db, 1), ["打开告警中心", "查看摄像头状态", "查看阈值变化"]

    alert_match = re.search(r"(?:告警|报警)\s*#?\s*(\d+)", message)
    if alert_match and any(k in message for k in ["研判", "解释", "为什么", "处置", "证据"]):
        alert = db.query(Alert).filter(Alert.id == int(alert_match.group(1))).first()
        if alert is None:
            return "没有找到这条告警，请确认告警 ID 是否正确。", ["打开告警中心", "查看最新告警"]
        analysis = alert_agent_analysis(db, alert)
        answer = (
            f"AI 研判结果：{analysis['risk_label']}。\n"
            f"画面/证据：{analysis['what_happened']}\n"
            f"触发原因：{analysis['why_triggered']}\n"
            f"误报可能性：{analysis['false_positive_risk']}。\n"
            f"建议处置：{analysis['recommended_action']}"
        )
        return answer, ["查看关键帧", "提交反馈", "查看轨迹"]

    alerts_total = db.query(Alert).count()
    pending_alerts = db.query(Alert).filter(Alert.is_confirmed.is_(False)).count()
    critical_alerts = db.query(Alert).filter(Alert.level.in_(["critical", "high"])).count()
    cameras = db.query(Camera).order_by(Camera.id.asc()).all()
    active_cameras = [c for c in cameras if c.is_active]
    rules_count = db.query(SceneRule).filter(SceneRule.is_enabled.is_(True)).count()
    if any(k in text for k in ["告警", "报警", "处置", "处理"]):
        return (
            f"告警研判 Agent：当前共有 {alerts_total} 条告警，其中 {pending_alerts} 条待确认，"
            f"{critical_alerts} 条属于高危或严重级别。建议按“高危级别 → 有关键帧 → 有轨迹异常分”的顺序复核，"
            "确认后提交真实告警、误报或暂不确定反馈，系统会把反馈用于后续阈值调整。",
            ["打开告警中心", "筛选高危告警", "查看误报反馈"],
        )
    if any(k in text for k in ["摄像头", "设备", "在线", "监控"]):
        names = "、".join(c.name for c in active_cameras[:5]) or "暂无启用摄像头"
        return (
            f"巡防报告 Agent：当前登记摄像头 {len(cameras)} 个，启用 {len(active_cameras)} 个。"
            f"前几个启用点位是：{names}。如需研判具体画面，请进入实时监控或告警详情查看关键帧。",
            ["进入实时监控", "添加摄像头", "检查 RTSP 地址"],
        )
    if any(k in text for k in ["规则", "禁区", "区域", "门", "方向"]):
        return (
            f"规则配置 Agent：当前启用场景规则 {rules_count} 条。你可以直接说“东门晚上 10 点后有人进入就报警”，"
            "我会先生成规则草案；只有你确认后，我才会写入数据库并启用规则。",
            ["生成规则草案", "打开场景规则", "查看规则风险"],
        )
    return (
        "我是灵犀巡防 Security Operations Agent，可以执行三类任务：告警研判、规则配置草案与确认写入、巡防日报/周报生成。"
        "你可以问：研判告警 1、东门晚上 10 点后有人进入就报警、生成今日巡防日报。",
        ["研判告警", "生成日报", "创建规则草案"],
    )
