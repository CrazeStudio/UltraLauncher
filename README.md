# UltraLauncher

A complete Minecraft launcher for Linux, written in pure Python with the standard library only. No pip installs.

It downloads Mojang's official version metadata, client, libraries, natives and assets with SHA-1 verification, builds the correct Java command line for Linux, and starts the game. A graphical interface (Tkinter) and a command-line interface are both included.

## Features

- **Play tab**: pick an instance and press Play. Anything missing is downloaded first, with progress shown.
- **Library tab**: a library of instances, each with its own game folder for saves, mods and options. Also a version browser with a snapshot toggle, and version pre-download.
- **Settings tab**: offline username, Java executable, memory, extra JVM arguments, and a shortcut to the data folder.
- **Downloads**: parallel, checksum-verified, written to a partial file then atomically renamed, and skipped when a valid copy already exists.
- **Natives**: both the legacy `natives` classifier format and the modern split `natives-linux` jars are handled and extracted with path checks.
- **Java check**: refuses to launch with a clear message if the installed Java is older than the version needs.
- **Logs**: each launch writes `ultralauncher-latest.log` in the instance folder.

## Requirements

- Linux (x86_64)
- Python 3.9 or newer
- Tkinter for the GUI: `sudo apt install python3-tk` (Debian/Ubuntu) or `sudo dnf install python3-tkinter` (Fedora)
- Java. Minecraft 1.20.5 and newer needs Java 21; older versions need 17 or 8.
  - Debian/Ubuntu: `sudo apt install openjdk-21-jre-headless`
  - Fedora: `sudo dnf install java-21-openjdk-headless`

## Running

```bash
cd UltraLauncher
python3 -m ultralauncher          # opens the GUI
```

Command line:

```bash
python3 -m ultralauncher versions           # releases only
python3 -m ultralauncher versions --all     # include snapshots and old versions
python3 -m ultralauncher install 1.21.4    # download a version
python3 -m ultralauncher instances         # list instances
python3 -m ultralauncher play "My World"   # install if needed, then start
```

All data (versions, libraries, assets, instances, settings) lives in `~/.ultralauncher`. Set `ULTRALAUNCHER_HOME` to move it.

## Accounts

Only **offline accounts** are supported. Your username is used directly, and the UUID is derived the same way Minecraft does for offline players. This works on any server running in offline mode, including your own.

Signing in with a paid Microsoft account is not implemented. It needs Microsoft OAuth plus Xbox and Minecraft service authentication, which is a separate piece of work.

## Layout

```
ultralauncher/
  __main__.py    CLI entry point; opens the GUI when no command is given
  gui.py         Tkinter interface (Play, Library, Settings)
  mojang.py      Version manifest, rule evaluation, library and asset installation
  downloader.py  Threaded, checksum-verified downloads
  launcher.py    Builds the Java command line and starts the game
  library.py     Instance library: JSON store, one game folder per instance
  settings.py    User settings
  auth.py        Offline account and UUID
  paths.py       Data directory layout
tests/test_core.py
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Troubleshooting

- **"Java not found"**: install Java (see Requirements), or set the full path to `java` in Settings, e.g. `/usr/lib/jvm/java-21-openjdk-amd64/bin/java`.
- **"needs Java 21 or newer"**: install a newer JDK and point Settings at it.
- **Game crashes on start**: read `ultralauncher-latest.log` in the instance's folder.
