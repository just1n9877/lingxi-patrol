from __future__ import annotations

import httpx

from app.config import settings
from app.services.multimodal_analysis.image_utils import prepare_image_inputs
from app.services.multimodal_analysis.provider_base import (
    ProviderAnalysisError,
    VisionAnalysisProvider,
    result_from_model_json,
)
from app.services.multimodal_analysis.schemas import AlertAnalysisContext, AlertAnalysisResult


def _chat_completions_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _context_prompt(context: AlertAnalysisContext) -> str:
    return (
        "You are an AI Security Operations Copilot. Analyze the alert using both image content "
        "and structured evidence. Return only strict JSON with these keys: scene_summary, "
        "visual_risk_assessment, rule_evidence, identity_assessment, trajectory_assessment, "
        "false_positive_risk, recommended_action, confidence, evidence_used.\n\n"
        f"Structured evidence:\n{context.model_dump_json(exclude={'frame_paths'})}"
    )


class OpenAICompatibleVisionProvider(VisionAnalysisProvider):
    name = "openai_compatible_vision"
    supports_images = True

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None) -> None:
        self.api_key = (api_key or settings.openai_compatible_api_key).strip()
        self.base_url = (base_url or settings.openai_compatible_base_url).strip().rstrip("/")
        self.model = (model or settings.openai_compatible_vision_model).strip()

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    async def analyze_alert(
        self,
        alert_context: AlertAnalysisContext,
        image_paths: list[str],
    ) -> AlertAnalysisResult:
        if not self.configured:
            raise ProviderAnalysisError("vision provider is not configured")
        prepared = prepare_image_inputs(image_paths)
        if not prepared.image_data_urls:
            raise ProviderAnalysisError("no usable keyframe image")

        content: list[dict[str, object]] = [{"type": "text", "text": _context_prompt(alert_context)}]
        content.extend(
            {"type": "image_url", "image_url": {"url": data_url}} for data_url in prepared.image_data_urls
        )
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        last_error = "vision provider request failed"
        for _ in range(2):
            try:
                async with httpx.AsyncClient(timeout=settings.multimodal_analysis_timeout_seconds) as client:
                    response = await client.post(_chat_completions_url(self.base_url), headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
                message = data["choices"][0]["message"]["content"]
                if isinstance(message, list):
                    message = "".join(str(part.get("text", "")) for part in message if isinstance(part, dict))
                if not isinstance(message, str):
                    raise ProviderAnalysisError("model returned unsupported content")
                return result_from_model_json(
                    context=alert_context,
                    content=message,
                    provider=self.name,
                    model=self.model,
                    mode="multimodal",
                    evidence_used=prepared.used_evidence + ["rule", "trajectory", "identity", "feedback"],
                )
            except ProviderAnalysisError:
                raise
            except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
                last_error = f"{exc.__class__.__name__}: vision provider request failed"
        raise ProviderAnalysisError(last_error)
