"""Mojang version metadata: install everything a Minecraft version needs on Linux."""
from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .downloader import download_file, download_many, fetch_bytes, fetch_json
from .paths import ASSETS_DIR, LIBRARIES_DIR, VERSIONS_DIR

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
ASSET_URL = "https://resources.download.minecraft.net"
OS_NAME = "linux"


@dataclass
class VersionFiles:
    id: str
    meta: dict
    client_jar: Path
    classpath: list[Path]
    natives_dir: Path
    asset_index_id: str


def list_versions() -> list[dict]:
    """Every entry in Mojang's manifest, newest first."""
    return fetch_json(MANIFEST_URL)["versions"]


def _os_matches(os_rule: dict) -> bool:
    if "name" in os_rule and os_rule["name"] != OS_NAME:
        return False
    if os_rule.get("arch") == "x86":  # 32-bit rules never apply on 64-bit Linux
        return False
    return True


def rules_allow(rules, features: dict | None = None) -> bool:
    """Evaluate Mojang rule lists. No rules means allowed. Otherwise the last matching rule wins."""
    if not rules:
        return True
    features = features or {}
    allowed = False
    for rule in rules:
        if "os" in rule and not _os_matches(rule["os"]):
            continue
        wanted = rule.get("features", {})
        if any(features.get(key, False) != value for key, value in wanted.items()):
            continue
        allowed = rule.get("action") == "allow"
    return allowed


def artifact_path(name: str) -> str:
    """'group:artifact:version[:classifier]' -> relative jar path inside the libraries folder."""
    group, artifact, version, *rest = name.split(":")
    classifier = f"-{rest[0]}" if rest else ""
    return f"{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}{classifier}.jar"


def _extract_natives(jar: Path, dest: Path) -> None:
    with zipfile.ZipFile(jar) as archive:
        for member in archive.namelist():
            path = Path(member)
            if member.endswith("/") or path.is_absolute() or ".." in path.parts:
                continue
            if path.parts and path.parts[0] == "META-INF":
                continue
            target = dest / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))


def install_version(version_id: str, progress=None) -> VersionFiles:
    """Download and prepare every file needed to run a version. Already-valid files are skipped."""
    report = progress or (lambda message, fraction=None: None)
    vdir = VERSIONS_DIR / version_id
    vdir.mkdir(parents=True, exist_ok=True)

    meta_file = vdir / f"{version_id}.json"
    if not meta_file.exists():
        report(f"Fetching metadata for {version_id}")
        entry = next((v for v in list_versions() if v["id"] == version_id), None)
        if entry is None:
            raise ValueError(f"Unknown Minecraft version: {version_id}")
        meta_file.write_bytes(fetch_bytes(entry["url"]))
    meta = json.loads(meta_file.read_text(encoding="utf-8"))

    report(f"Downloading client for {version_id}")
    client = meta["downloads"]["client"]
    client_jar = vdir / f"{version_id}.jar"
    download_file(client["url"], client_jar, client.get("sha1"))

    jobs: dict[str, tuple] = {}
    classpath: list[Path] = []
    native_artifacts: list[dict] = []

    for lib in meta.get("libraries", []):
        if not rules_allow(lib.get("rules")):
            continue
        name = lib["name"]
        downloads = lib.get("downloads", {})
        artifact = downloads.get("artifact")

        if ":natives-" in name:  # modern split natives: a native-only jar, never on the classpath
            if name.endswith(f":natives-{OS_NAME}") and artifact:
                native_artifacts.append(artifact)
            artifact = None
        elif "natives" in lib:  # legacy: main jar goes on the classpath, classifier jar is extracted
            classifier = lib["natives"].get(OS_NAME)
            if classifier:
                native = downloads.get("classifiers", {}).get(classifier.replace("${arch}", "64"))
                if native:
                    native_artifacts.append(native)

        if artifact is None and "url" in lib and ":natives-" not in name:
            path = artifact_path(name)  # very old libraries only carry a repository URL
            artifact = {"path": path, "url": lib["url"] + path, "sha1": None}
        if artifact:
            dest = LIBRARIES_DIR / artifact["path"]
            jobs[str(dest)] = (artifact["url"], dest, artifact.get("sha1"))
            classpath.append(dest)

    for native in native_artifacts:
        dest = LIBRARIES_DIR / native["path"]
        jobs[str(dest)] = (native["url"], dest, native.get("sha1"))

    report(f"Downloading {len(jobs)} libraries")
    download_many(list(jobs.values()), workers=8,
                  progress=lambda done, total: report(f"Libraries {done}/{total}", done / total))

    natives_dir = vdir / "natives"
    natives_dir.mkdir(exist_ok=True)
    for native in native_artifacts:
        _extract_natives(LIBRARIES_DIR / native["path"], natives_dir)

    index = meta["assetIndex"]
    index_file = ASSETS_DIR / "indexes" / f"{index['id']}.json"
    download_file(index["url"], index_file, index.get("sha1"))
    objects = json.loads(index_file.read_text(encoding="utf-8"))["objects"]
    asset_jobs: dict[str, tuple] = {}
    for info in objects.values():
        digest = info["hash"]
        asset_jobs[digest] = (f"{ASSET_URL}/{digest[:2]}/{digest}",
                              ASSETS_DIR / "objects" / digest[:2] / digest, digest)

    report(f"Downloading {len(asset_jobs)} assets")
    download_many(list(asset_jobs.values()), workers=16,
                  progress=lambda done, total: report(f"Assets {done}/{total}", done / total))

    report(f"{version_id} is ready", 1.0)
    return VersionFiles(version_id, meta, client_jar, classpath, natives_dir, index["id"])
