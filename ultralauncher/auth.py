"""Offline accounts. The UUID matches what Minecraft derives for offline-mode players."""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Account:
    name: str
    uuid: str


def offline_account(name: str) -> Account:
    name = name.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
        raise ValueError("Username must be 3-16 characters: letters, digits or underscore")
    digest = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest())
    digest[6] = (digest[6] & 0x0F) | 0x30  # version 3, as Java's UUID.nameUUIDFromBytes
    digest[8] = (digest[8] & 0x3F) | 0x80  # IETF variant
    return Account(name, str(uuid.UUID(bytes=bytes(digest))))
