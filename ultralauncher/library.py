"""Instance library: named game setups, each with its own game folder (saves, mods, options)."""
from __future__ import annotations

import datetime
import json
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from .paths import INSTANCES_DIR, INSTANCES_FILE, ensure_dirs


@dataclass
class Instance:
    name: str
    version: str
    game_dir: str
    created: str


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "instance"


def load_instances() -> list[Instance]:
    try:
        raw = json.loads(INSTANCES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [Instance(**item) for item in raw]


def _save(instances: list[Instance]) -> None:
    ensure_dirs()
    INSTANCES_FILE.write_text(json.dumps([asdict(i) for i in instances], indent=2), encoding="utf-8")


def find_instance(name: str) -> Instance:
    for instance in load_instances():
        if instance.name == name:
            return instance
    raise ValueError(f"No instance named '{name}'")


def add_instance(name: str, version: str) -> Instance:
    name = name.strip()
    if not name:
        raise ValueError("Give the instance a name")
    instances = load_instances()
    if any(i.name.lower() == name.lower() for i in instances):
        raise ValueError(f"An instance called '{name}' already exists")
    taken = {Path(i.game_dir).name for i in instances}
    folder, n = _slug(name), 2
    while folder in taken:
        folder = f"{_slug(name)}-{n}"
        n += 1
    instance = Instance(name, version, str(INSTANCES_DIR / folder), datetime.date.today().isoformat())
    instances.append(instance)
    _save(instances)
    return instance


def remove_instance(name: str, delete_files: bool = False) -> None:
    instances = load_instances()
    target = next((i for i in instances if i.name == name), None)
    if target is None:
        raise ValueError(f"No instance named '{name}'")
    _save([i for i in instances if i is not target])
    game_dir = Path(target.game_dir).resolve()
    # Only ever delete folders inside the instances directory
    if delete_files and game_dir.is_relative_to(INSTANCES_DIR.resolve()):
        shutil.rmtree(game_dir, ignore_errors=True)
