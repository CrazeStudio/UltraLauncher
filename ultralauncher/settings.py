"""User settings, stored as JSON in the data folder."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields

from .paths import CONFIG_FILE, ensure_dirs


@dataclass
class Settings:
    username: str = "Player"
    java_path: str = "java"
    memory_mb: int = 2048
    jvm_args: str = ""

    def save(self) -> None:
        ensure_dirs()
        CONFIG_FILE.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")


def load_settings() -> Settings:
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in data.items() if k in known})
