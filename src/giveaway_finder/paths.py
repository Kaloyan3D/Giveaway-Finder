from __future__ import annotations

import shutil
import sys
from pathlib import Path


def app_root() -> Path:
    """Writable application directory, beside the executable when frozen."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def bundled_root() -> Path:
    return Path(getattr(sys, "_MEIPASS", app_root()))


def ensure_runtime_dirs() -> Path:
    root = app_root()
    for name in ("config", "output", "logs", "data"):
        (root / name).mkdir(parents=True, exist_ok=True)
    bundled_config = bundled_root() / "config"
    for name in ("settings.json", "queries.json", "sources.json"):
        target = root / "config" / name
        source = bundled_config / name
        if not target.exists() and source.exists() and source.resolve() != target.resolve():
            shutil.copy2(source, target)
    return root

