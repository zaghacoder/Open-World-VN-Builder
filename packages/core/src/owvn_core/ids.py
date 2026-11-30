from __future__ import annotations

import re
import secrets
import unicodedata


def slugify(value: str, *, fallback: str = "project") -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_value).strip("_")
    slug = re.sub(r"_+", "_", slug)
    if not slug:
        slug = fallback
    if not slug[0].isalpha():
        slug = f"{fallback}_{slug}"
    return slug[:48]


def new_project_id(name: str) -> str:
    return f"prj_{slugify(name, fallback='world')}_{secrets.token_hex(3)}"


def new_record_id(prefix: str, name: str, used: set[str] | None = None) -> str:
    used = used or set()
    base = f"{slugify(prefix, fallback='id')}_{slugify(name, fallback='record')}"[:56]
    candidate = base
    counter = 2
    while candidate in used:
        candidate = f"{base}_{counter}"
        counter += 1
    return candidate


def unique_id(base: str, used: set[str]) -> str:
    candidate = base
    counter = 2
    while candidate in used:
        candidate = f"{base}_{counter}"
        counter += 1
    return candidate
