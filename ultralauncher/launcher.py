"""Turn an installed version, an account and the settings into a running Minecraft process."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from . import __version__
from .auth import Account
from .library import Instance
from .mojang import VersionFiles, install_version, rules_allow
from .paths import ASSETS_DIR, LIBRARIES_DIR, ensure_dirs
from .settings import Settings


def resolve_java(java_path: str) -> str:
    exe = shutil.which(java_path)
    if exe is None and os.path.isfile(java_path) and os.access(java_path, os.X_OK):
        exe = java_path
    if exe is None:
        raise RuntimeError(
            f"Java not found: '{java_path}'. Install a JDK (e.g. openjdk-21-jre-headless) "
            "or set the full path to java in Settings."
        )
    return exe


def java_major(exe: str) -> int | None:
    try:
        out = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r'version "(\d+)(?:\.(\d+))?', out.stderr + out.stdout)
    if not match:
        return None
    major = int(match.group(1))
    return int(match.group(2)) if major == 1 and match.group(2) else major  # Java 8 reports 1.8


def _substitute(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("${" + key + "}", value)
    return text


def _expand(entries: list, values: dict[str, str]) -> list[str]:
    out: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            out.append(_substitute(entry, values))
            continue
        if not rules_allow(entry.get("rules")):
            continue
        value = entry["value"]
        for item in (value if isinstance(value, list) else [value]):
            out.append(_substitute(item, values))
    return out


def build_command(vf: VersionFiles, game_dir: Path, account: Account, settings: Settings, java: str) -> list[str]:
    classpath = os.pathsep.join(str(p) for p in [*vf.classpath, vf.client_jar])
    values = {
        "auth_player_name": account.name,
        "auth_uuid": account.uuid,
        "auth_access_token": "0",
        "auth_xuid": "0",
        "clientid": "0",
        "user_type": "legacy",
        "version_name": vf.id,
        "version_type": vf.meta.get("type", "release"),
        "game_directory": str(game_dir),
        "assets_root": str(ASSETS_DIR),
        "assets_index_name": vf.asset_index_id,
        "natives_directory": str(vf.natives_dir),
        "library_directory": str(LIBRARIES_DIR),
        "classpath_separator": os.pathsep,
        "classpath": classpath,
        "launcher_name": "UltraLauncher",
        "launcher_version": __version__,
        "resolution_width": "854",
        "resolution_height": "480",
        "user_properties": "{}",
    }

    if "arguments" in vf.meta:  # 1.13 and newer
        jvm = _expand(vf.meta["arguments"].get("jvm", []), values)
        game = _expand(vf.meta["arguments"].get("game", []), values)
    else:  # legacy single-string format
        jvm = [f"-Djava.library.path={vf.natives_dir}", "-cp", classpath]
        game = shlex.split(_substitute(vf.meta.get("minecraftArguments", ""), values))

    return [
        java,
        f"-Xmx{settings.memory_mb}M",
        *shlex.split(settings.jvm_args),
        *jvm,
        vf.meta["mainClass"],
        *game,
    ]


def play_instance(instance: Instance, settings: Settings, account: Account, progress) -> tuple[int, Path]:
    """Install anything missing, check Java, and start the game. Returns (pid, log file path)."""
    ensure_dirs()
    java = resolve_java(settings.java_path)
    vf = install_version(instance.version, progress)

    required = vf.meta.get("javaVersion", {}).get("majorVersion", 8)
    found = java_major(java)
    if found is not None and found < required:
        raise RuntimeError(
            f"Minecraft {vf.id} needs Java {required} or newer, but {java} is Java {found}. "
            "Install a newer JDK and point Settings at it."
        )

    game_dir = Path(instance.game_dir)
    game_dir.mkdir(parents=True, exist_ok=True)
    progress("Starting Minecraft")
    command = build_command(vf, game_dir, account, settings, java)
    log_path = game_dir / "ultralauncher-latest.log"
    with open(log_path, "w", encoding="utf-8") as log:
        process = subprocess.Popen(command, cwd=game_dir, stdout=log, stderr=subprocess.STDOUT)
    return process.pid, log_path
