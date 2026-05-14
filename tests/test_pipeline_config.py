from pathlib import Path

from services.pipeline_config import resolve_weights_path


def test_resolve_weights_path_prefers_project_root_file(tmp_path: Path) -> None:
    weights = tmp_path / "yolov10s.pt"
    weights.write_bytes(b"local weights")

    resolved = resolve_weights_path("yolov10s.pt", tmp_path)

    assert resolved == str(weights)


def test_resolve_weights_path_keeps_missing_relative_name(tmp_path: Path) -> None:
    assert resolve_weights_path("missing.pt", tmp_path) == "missing.pt"
