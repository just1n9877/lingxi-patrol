import json
import urllib.error
import urllib.request

from app.config import settings


class DeepSeekError(RuntimeError):
    """Raised when the configured chat provider cannot return a usable answer."""


def _provider_config() -> tuple[str, str, str, str] | None:
    provider = settings.ai_provider
    if provider in {"volcengine", "doubao", "ark"}:
        if settings.volcengine_api_key and settings.volcengine_model:
            return "volcengine_doubao", settings.volcengine_api_key, settings.volcengine_api_url, settings.volcengine_model
        return None
    if provider == "deepseek":
        if settings.deepseek_api_key:
            return "deepseek", settings.deepseek_api_key, settings.deepseek_api_url, settings.deepseek_model
        return None
    if settings.volcengine_api_key and settings.volcengine_model:
        return "volcengine_doubao", settings.volcengine_api_key, settings.volcengine_api_url, settings.volcengine_model
    if settings.deepseek_api_key:
        return "deepseek", settings.deepseek_api_key, settings.deepseek_api_url, settings.deepseek_model
    return None


def configured_provider_name() -> str | None:
    cfg = _provider_config()
    return cfg[0] if cfg else None


def is_deepseek_configured() -> bool:
    return bool(settings.deepseek_api_key)


def is_llm_configured() -> bool:
    return _provider_config() is not None


def _system_prompt(context: dict) -> str:
    context_json = json.dumps(context, ensure_ascii=False, default=str, indent=2)
    return (
        "你是灵犀巡防智慧园区平台的 Security Operations Agent，不是泛用聊天机器人。\n"
        "你有三个明确职责：1）告警研判：解释高危程度、触发原因、轨迹/关键帧/规则证据和处置建议；"
        "2）规则配置：先给规则草案，必须等用户确认后才能写入；"
        "3）巡防报告：基于告警、摄像头状态和误报反馈生成日报或周报。\n"
        "你需要用中文回答，语气专业、简洁、可执行。\n"
        "只能基于用户问题和给定系统上下文回答，不要编造摄像头画面、人员身份、告警证据或实时状态。\n"
        "如果上下文不足以确认事实，请明确说明，并给出下一步应查看的系统页面或数据。\n"
        "涉及安全处置时，优先建议查看证据帧、告警原因、摄像头状态和人工确认反馈。\n\n"
        "请只返回 JSON，不要返回 Markdown 代码块。格式：\n"
        '{"answer":"给用户看的完整回答","suggestions":["下一步操作1","下一步操作2","下一步操作3"]}\n'
        "suggestions 最多 4 个，每个不超过 16 个中文字符。\n\n"
        f"当前系统上下文：\n{context_json}"
    )


def _clean_suggestions(value: object) -> list[str]:
    if not isinstance(value, list):
        return []

    suggestions: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if not text or text in seen:
            continue
        suggestions.append(text[:32])
        seen.add(text)
        if len(suggestions) >= 4:
            break
    return suggestions


def _parse_assistant_content(content: str) -> tuple[str, list[str]]:
    text = content.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text, []

    if not isinstance(data, dict):
        return text, []

    answer = data.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        return text, []
    return answer.strip(), _clean_suggestions(data.get("suggestions"))


def chat_with_llm(message: str, context: dict) -> tuple[str, list[str], str]:
    cfg = _provider_config()
    if cfg is None:
        raise DeepSeekError("No chat provider is configured")
    provider, api_key, api_url, model = cfg

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": _system_prompt(context)},
            {"role": "user", "content": message},
        ],
        "temperature": settings.deepseek_temperature,
        "response_format": {"type": "json_object"},
        "stream": False,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        api_url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=settings.deepseek_timeout_sec) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise DeepSeekError(f"{provider} API HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise DeepSeekError(f"{provider} API request failed: {exc.reason}") from exc
    except TimeoutError as exc:
        raise DeepSeekError(f"{provider} API request timed out") from exc

    try:
        data = json.loads(raw)
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise DeepSeekError(f"{provider} API returned an unexpected response") from exc

    if not isinstance(content, str) or not content.strip():
        raise DeepSeekError(f"{provider} API returned an empty answer")
    answer, suggestions = _parse_assistant_content(content)
    return answer, suggestions, provider


def chat_with_deepseek(message: str, context: dict) -> tuple[str, list[str]]:
    if not settings.deepseek_api_key:
        raise DeepSeekError("DEEPSEEK_API_KEY is not configured")
    answer, suggestions, _ = chat_with_llm(message, context)
    return answer, suggestions
