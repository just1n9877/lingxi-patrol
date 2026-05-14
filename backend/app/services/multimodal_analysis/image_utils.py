from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

from app.config import settings


@dataclass(frozen=True)
class PreparedImages:
    image_data_urls: list[str]
    used_evidence: list[str]
    skipped: list[str]


def _display_name(path: str) -> str:
    return Path(path.replace("\\", "/")).name or "image"


def _storage_root() -> Path:
    return (settings.project_root / "storage").resolve()


def _resolve_storage_image(path: str) -> Path | None:
    if not path:
        return None
    raw = Path(path)
    candidate = raw if raw.is_absolute() else settings.project_root / raw
    try:
        resolved = candidate.resolve()
    except OSError:
        return None
    root = _storage_root()
    if resolved == root or root not in resolved.parents:
        return None
    return resolved


def _encode_resized_jpeg(path: Path, size_limit_bytes: int) -> str | None:
    try:
        import cv2  # type: ignore[import-untyped]
    except ImportError:
        return None
    image = cv2.imread(str(path))
    if image is None:
        return None
    height, width = image.shape[:2]
    longest = max(height, width)
    if longest > 1280:
        scale = 1280 / float(longest)
        image = cv2.resize(image, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)
    for quality in (85, 75, 65, 55):
        ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if ok:
            raw = encoded.tobytes()
            if len(raw) <= size_limit_bytes:
                return base64.b64encode(raw).decode("ascii")
    return None


def prepare_image_inputs(
    frame_paths: list[str],
    *,
    max_images: int | None = None,
    max_size_mb: float | None = None,
) -> PreparedImages:
    limit = max_images if max_images is not None else settings.multimodal_max_images
    size_limit_mb = max_size_mb if max_size_mb is not None else settings.multimodal_image_max_size_mb
    size_limit_bytes = int(size_limit_mb * 1024 * 1024)
    image_data_urls: list[str] = []
    used: list[str] = []
    skipped: list[str] = []

    for path in frame_paths[: max(0, limit)]:
        name = _display_name(path)
        resolved = _resolve_storage_image(path)
        if resolved is None:
            skipped.append(f"unsafe:{name}")
            continue
        if not resolved.exists():
            skipped.append(f"missing:{name}")
            continue
        suffix = resolved.suffix.lower()
        mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}.get(suffix.lstrip("."))
        if mime is None:
            skipped.append(f"unsupported:{name}")
            continue
        if resolved.stat().st_size > size_limit_bytes:
            payload = _encode_resized_jpeg(resolved, size_limit_bytes)
            if payload is None:
                skipped.append(f"too_large:{name}")
                continue
            mime = "image/jpeg"
        else:
            payload = base64.b64encode(resolved.read_bytes()).decode("ascii")
        image_data_urls.append(f"data:{mime};base64,{payload}")
        used.append(f"keyframe:{name}")

    return PreparedImages(image_data_urls=image_data_urls, used_evidence=used, skipped=skipped)
