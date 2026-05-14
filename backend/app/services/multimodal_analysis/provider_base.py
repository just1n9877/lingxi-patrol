from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any

from app.services.multimodal_analysis.schemas import AlertAnalysisContext, AlertAnalysisResult, AnalysisMode


class ProviderAnalysisError(RuntimeError):
    """Raised for sanitized provider failures that may be shown as fallback reasons."""


class VisionAnalysisProvider(ABC):
    name: str
    supports_images: bool

    @abstractmethod
    async def analyze_alert(
        self,
        alert_context: AlertAnalysisContext,
        image_paths: list[str],
    ) -> AlertAnalysisResult:
        raise NotImplementedError


def extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start < 0 or end <= start:
            raise ProviderAnalysisError("model returned invalid JSON") from None
        try:
            data = json.loads(stripped[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ProviderAnalysisError("model returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise ProviderAnalysisError("model returned non-object JSON")
    return data


def result_from_model_json(
    *,
    context: AlertAnalysisContext,
    content: str,
    provider: str,
    model: str,
    mode: AnalysisMode,
    evidence_used: list[str],
) -> AlertAnalysisResult:
    data = extract_json_object(content)
    return AlertAnalysisResult(
        mode=mode,
        provider=provider,
        model=model,
        status="success",
        scene_summary=str(data.get("scene_summary") or "模型未返回画面摘要。"),
        visual_risk_assessment=str(data.get("visual_risk_assessment") or "模型未返回视觉风险判断。"),
        rule_evidence=str(data.get("rule_evidence") or context.rule_reason or "未提供规则依据。"),
        identity_assessment=str(data.get("identity_assessment") or context.identity_status or "unknown"),
        trajectory_assessment=str(data.get("trajectory_assessment") or context.trajectory_summary or "未提供轨迹证据。"),
        false_positive_risk=str(data.get("false_positive_risk") or "未评估。"),
        recommended_action=str(data.get("recommended_action") or "请值班人员复核告警证据。"),
        confidence=data.get("confidence", 0.5),
        evidence_used=[str(x) for x in data.get("evidence_used", evidence_used)] or evidence_used,
        raw_model_output=content[:4000],
    )
