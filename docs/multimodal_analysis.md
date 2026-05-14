# Multimodal Alert Analysis

Lingxi Patrol separates three analysis modes:

- `multimodal`: a vision-capable model received keyframe image data and structured alert evidence.
- `evidence_only`: no external model interpreted the image; the system generated a traceable explanation from rules, trajectory, identity, feedback, and keyframe references.
- `llm_text_only`: reserved for text-only LLM enhancement. Text-only providers must not be labeled as multimodal.

## What It Does

When a configured vision provider is available, the backend sends up to `MULTIMODAL_MAX_IMAGES` keyframes as base64 data URLs plus a sanitized `AlertAnalysisContext` to the model. The model is required to return structured JSON. The backend validates the result, clamps confidence to `0..1`, persists it in `alert_ai_analyses`, and the alert page displays the latest analysis.

Without a vision provider, or if images are missing, too large, outside `storage/`, unsupported, or the model call fails, the analyzer falls back to `EvidenceOnlyProvider`. The alert flow continues and the UI shows Evidence Only or Fallback.

## Architecture

1. Alert is written to SQLite.
2. `schedule_alert_analysis(alert_id)` starts a background analysis thread.
3. `build_alert_context` converts ORM rows into safe structured evidence.
4. Analyzer selects `ArkVisionProvider`, `OpenAICompatibleVisionProvider`, or `EvidenceOnlyProvider`.
5. `image_utils` validates keyframes under `storage/`, enforces image count and size limits, and creates data URLs.
6. Provider returns `AlertAnalysisResult`.
7. Result is saved in `alert_ai_analyses`.
8. Frontend reads `/alerts/{alert_id}/analysis` or `/api/alerts/{alert_id}/analysis`.

## Provider Selection

Default selection is `AI_ANALYSIS_MODE=auto` and `AI_PROVIDER=auto`.

- If `MULTIMODAL_ENABLE=false`, use `evidence_only`.
- If `ARK_API_KEY` and `ARK_VISION_MODEL` are set, Ark vision is preferred.
- Else if `OPENAI_COMPATIBLE_API_KEY`, `OPENAI_COMPATIBLE_BASE_URL`, and `OPENAI_COMPATIBLE_VISION_MODEL` are set, the OpenAI-compatible vision provider is used.
- Else use `evidence_only`.
- `DEEPSEEK_API_KEY` is treated as text-only capability and is not marked as multimodal.

## API

- `GET /alerts/{alert_id}/analysis`
- `POST /alerts/{alert_id}/analysis/run`
- `GET /ai/providers/status`

The same endpoints are also exposed under `/api/...` for API-gateway style deployments.

## Security

- Analysis endpoints require login.
- The backend never accepts arbitrary image paths from the client.
- Keyframes are read only from `storage/`.
- Absolute local paths and API keys are not returned to the frontend.
- External provider failures are converted into fallback results, not tracebacks.

## Fallback Strategy

Fallback happens when no vision provider is configured, the keyframe is missing or invalid, the path is outside `storage/`, the provider times out, or the model returns bad JSON.

In fallback, `mode=evidence_only`, `status=fallback`, and `error_message` contains a sanitized reason.

## FAQ

**Does evidence_only inspect image pixels?** No. It references keyframe filenames as evidence but does not claim visual understanding.

**Can DeepSeek be multimodal here?** Not unless a real image-capable endpoint is added. Current DeepSeek config is text-only.

**Where are results stored?** SQLite table `alert_ai_analyses`. One alert may have many analyses; the frontend shows the latest.
