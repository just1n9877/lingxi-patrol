from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

_TMPDIR = Path(tempfile.mkdtemp(prefix="lingxi-pytest-"))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{Path(_TMPDIR, 'pytest.db').as_posix()}")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MEDIAMTX_ENABLED", "false")
