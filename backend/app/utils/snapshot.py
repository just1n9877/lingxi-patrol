from __future__ import annotations

import time


class SnapshotError(RuntimeError):
    pass


class SnapshotDependencyError(SnapshotError):
    pass


_CACHE: dict[str, tuple[float, bytes]] = {}


def capture_rtsp_snapshot(rtsp_url: str, ttl_sec: int = 30) -> bytes:
    now = time.monotonic()
    cached = _CACHE.get(rtsp_url)
    if cached and now - cached[0] < ttl_sec:
        return cached[1]

    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise SnapshotDependencyError("OpenCV 未安装，无法获取摄像头截图") from exc

    cap = cv2.VideoCapture(rtsp_url)
    cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000)
    cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000)
    try:
        ok, frame = cap.read()
    finally:
        cap.release()

    if not ok or frame is None:
        raise SnapshotError("摄像头离线或无法连接")

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if float(np.mean(gray)) < 10:
        raise SnapshotError("画面异常，请检查摄像头")

    ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise SnapshotError("截图编码失败")

    data = buffer.tobytes()
    _CACHE[rtsp_url] = (now, data)
    return data
