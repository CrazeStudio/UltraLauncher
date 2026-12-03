"""Small HTTP helpers: retried fetches, SHA-1 verification and parallel downloads."""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

USER_AGENT = "UltraLauncher/1.0 (+https://github.com/CrazeStudio/UltraLauncher)"


def sha1_of(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_bytes(url: str, retries: int = 3) -> bytes:
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Could not download {url}: {last_error}")


def fetch_json(url: str):
    return json.loads(fetch_bytes(url))


def download_file(url: str, dest: Path, sha1: str | None = None) -> bool:
    """Download url to dest unless a valid copy is already there. Returns True if it downloaded."""
    if dest.exists() and (sha1 is None or sha1_of(dest) == sha1):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = fetch_bytes(url)
    if sha1 and hashlib.sha1(data).hexdigest() != sha1:
        raise RuntimeError(f"Checksum mismatch for {url}")
    partial = dest.parent / (dest.name + ".part")
    partial.write_bytes(data)
    os.replace(partial, dest)
    return True


def download_many(jobs, workers: int = 8, progress=None) -> None:
    """jobs: list of (url, dest, sha1). progress(done, total) is called as each file finishes."""
    total = len(jobs)
    if not total:
        return
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(download_file, url, dest, sha1) for url, dest, sha1 in jobs]
        for future in as_completed(futures):
            future.result()
            done += 1
            if progress:
                progress(done, total)
