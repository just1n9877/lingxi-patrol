from __future__ import annotations

from app.config import settings
from app.services.multimodal_analysis.openai_compatible_vision_provider import OpenAICompatibleVisionProvider


class ArkVisionProvider(OpenAICompatibleVisionProvider):
    name = "ark_vision"

    def __init__(self) -> None:
        super().__init__(
            api_key=settings.ark_api_key,
            base_url=settings.ark_base_url,
            model=settings.ark_vision_model,
        )
