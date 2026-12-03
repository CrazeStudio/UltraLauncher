"""Entry point: `python3 -m ultralauncher [command]`. With no command the GUI opens."""
from __future__ import annotations

import argparse
import sys

from .auth import offline_account
from .launcher import play_instance
from .library import find_instance, load_instances
from .mojang import install_version, list_versions
from .paths import ensure_dirs
from .settings import load_settings


def _progress(message: str, fraction: float | None = None) -> None:
    suffix = f" {fraction * 100:.0f}%" if fraction is not None else ""
    print(f"\r{message}{suffix}".ljust(72), end="", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ultralauncher", description="UltraLauncher for Linux")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("gui", help="open the graphical launcher (default)")
    versions = sub.add_parser("versions", help="list Minecraft versions")
    versions.add_argument("--all", action="store_true", help="include snapshots and old versions")
    sub.add_parser("instances", help="list instances")
    install = sub.add_parser("install", help="download a version")
    install.add_argument("version")
    play = sub.add_parser("play", help="install if needed and start an instance")
    play.add_argument("instance")
    args = parser.parse_args(argv)

    ensure_dirs()
    if args.command in (None, "gui"):
        from .gui import run

        run()
        return 0

    try:
        if args.command == "versions":
            for entry in list_versions():
                if args.all or entry["type"] == "release":
                    print(f"{entry['id']:<16} {entry['type']}")
        elif args.command == "instances":
            for inst in load_instances():
                print(f"{inst.name:<24} {inst.version:<12} {inst.game_dir}")
        elif args.command == "install":
            files = install_version(args.version, _progress)
            print(f"\nInstalled {files.id}")
        elif args.command == "play":
            instance = find_instance(args.instance)
            settings = load_settings()
            account = offline_account(settings.username)
            pid, log = play_instance(instance, settings, account, _progress)
            print(f"\nMinecraft started (PID {pid}). Log: {log}")
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"\nerror: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
