"""Where UltraLauncher keeps its data."""
import os
from pathlib import Path

HOME = Path(os.environ.get("ULTRALAUNCHER_HOME", Path.home() / ".ultralauncher"))
VERSIONS_DIR = HOME / "versions"
LIBRARIES_DIR = HOME / "libraries"
ASSETS_DIR = HOME / "assets"
INSTANCES_DIR = HOME / "instances"
CONFIG_FILE = HOME / "config.json"
INSTANCES_FILE = HOME / "instances.json"


def ensure_dirs() -> None:
    for folder in (VERSIONS_DIR, LIBRARIES_DIR, ASSETS_DIR / "indexes", ASSETS_DIR / "objects", INSTANCES_DIR):
        folder.mkdir(parents=True, exist_ok=True)
