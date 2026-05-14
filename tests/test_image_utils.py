from __future__ import annotations

from pathlib import Path

from app.config import settings
from app.services.multimodal_analysis.image_utils import prepare_image_inputs


def test_prepare_image_inputs_encodes_allowed_storage_image(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "project_root", tmp_path)
    frame = tmp_path / "storage" / "frames" / "alert-1.jpg"
    frame.parent.mkdir(parents=True)
    frame.write_bytes(b"\xff\xd8\xff\xe0test-jpeg\xff\xd9")

    result = prepare_image_inputs(["storage/frames/alert-1.jpg"], max_images=3, max_size_mb=5)

    assert len(result.image_data_urls) == 1
    assert result.image_data_urls[0].startswith("data:image/jpeg;base64,")
    assert result.used_evidence == ["keyframe:alert-1.jpg"]
    assert result.skipped == []


def test_prepare_image_inputs_skips_missing_and_traversal_paths(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "project_root", tmp_path)
    outside = tmp_path / "secret.jpg"
    outside.write_bytes(b"\xff\xd8secret\xff\xd9")

    result = prepare_image_inputs(["storage/frames/missing.jpg", "../secret.jpg"], max_images=3, max_size_mb=5)

    assert result.image_data_urls == []
    assert "missing:missing.jpg" in result.skipped
    assert "unsafe:secret.jpg" in result.skipped
