from __future__ import annotations

import hashlib
import mimetypes
import os
import shutil
import struct
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .errors import ProjectError
from .ids import slugify
from .models import Asset, AssetRegistry, AssetKind, validate_asset_path


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
AUDIO_EXTENSIONS = {".ogg", ".opus", ".wav", ".mp3", ".flac"}
FONT_EXTENSIONS = {".ttf", ".otf", ".woff", ".woff2"}


def asset_kind_for(path: Path, explicit: str | None = None) -> AssetKind:
    if explicit:
        if explicit not in {"image", "audio", "font", "other"}:
            raise ProjectError(f"Unknown asset kind: {explicit}")
        return explicit  # type: ignore[return-value]
    suffix = path.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in AUDIO_EXTENSIONS:
        return "audio"
    if suffix in FONT_EXTENSIONS:
        return "font"
    return "other"


def _mime(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def _png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    return None


def _gif_size(data: bytes) -> tuple[int, int] | None:
    if len(data) >= 10 and data[:6] in {b"GIF87a", b"GIF89a"}:
        return struct.unpack("<HH", data[6:10])
    return None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    offset = 2
    while offset + 9 < len(data):
        if data[offset] != 0xFF:
            offset += 1
            continue
        marker = data[offset + 1]
        if marker in {0xD8, 0xD9}:
            offset += 2
            continue
        if marker == 0xDA:
            break
        length = struct.unpack(">H", data[offset + 2 : offset + 4])[0]
        if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
            height, width = struct.unpack(">HH", data[offset + 5 : offset + 9])
            return width, height
        offset += 2 + length
    return None


def _webp_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8X":
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
        return width, height
    if chunk == b"VP8 ":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if chunk == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def image_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    for reader in (_png_size, _gif_size, _jpeg_size, _webp_size):
        size = reader(data)
        if size:
            return size
    return None


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _unique(values: list[str], candidate: str) -> str:
    if candidate not in values:
        return candidate
    stem, extension = os.path.splitext(candidate)
    for index in range(2, 10000):
        alternative = f"{stem}_{index}{extension}"
        if alternative not in values:
            return alternative
    raise ProjectError("Could not allocate a unique asset name")


def import_asset(
    root: Path | str,
    registry: AssetRegistry,
    source: Path | str,
    *,
    name: str | None = None,
    kind: str | None = None,
    tags: list[str] | None = None,
    description: str = "",
) -> tuple[AssetRegistry, Asset]:
    """Copy an asset into the project and return the updated registry.

    The returned registry is not written; the caller owns persistence. Importing
    an identical file is idempotent and returns the existing record.
    """

    project_root = Path(root).resolve()
    source_path = Path(source).resolve()
    if not source_path.is_file():
        raise ProjectError(f"Asset source is not a file: {source_path}")
    if source_path.stat().st_size > 512 * 1024 * 1024:
        raise ProjectError("Assets larger than 512 MB are not supported")
    digest = _hash(source_path)
    existing = next((asset for asset in registry.assets if asset.sha256 == digest), None)
    if existing is not None:
        return registry, existing
    kind_value = asset_kind_for(source_path, kind)
    folder = {"image": "images", "audio": "audio", "font": "fonts"}.get(kind_value, "other")
    stem = slugify(source_path.stem, fallback="asset")
    suffix = source_path.suffix.lower()
    paths = [asset.path.lower() for asset in registry.assets]
    path = _unique(paths, f"{folder}/{stem}{suffix}")
    ids = [asset.id for asset in registry.assets]
    asset_id = _unique(ids, slugify(stem, fallback="asset"))
    validate_asset_path(path)
    target = project_root / "assets" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    os.close(fd)
    temporary_path = Path(temporary)
    try:
        shutil.copyfile(source_path, temporary_path)
        os.replace(temporary_path, target)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
    width = height = None
    if kind_value == "image":
        dimensions = image_dimensions(target)
        if dimensions:
            width, height = dimensions
    asset = Asset(
        id=asset_id,
        name=(name or source_path.stem.replace("_", " ").replace("-", " ").title()).strip(),
        kind=kind_value,
        path=path,
        sha256=digest,
        size=target.stat().st_size,
        mime=_mime(source_path),
        width=width,
        height=height,
        tags=tags or [],
        description=description,
        imported_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    return AssetRegistry(assets=[*registry.assets, asset]), asset


def remove_asset(
    root: Path | str, registry: AssetRegistry, asset_id: str
) -> tuple[AssetRegistry, Asset]:
    asset = registry.by_id(asset_id)
    if asset is None:
        raise ProjectError(f"Unknown asset: {asset_id}")
    path = Path(root).resolve() / "assets" / asset.path
    if path.is_file():
        path.unlink()
    remaining = [item for item in registry.assets if item.id != asset_id]
    return AssetRegistry(assets=remaining), asset


def check_asset_file(asset: Asset, root: Path) -> bool:
    return (root / "assets" / asset.path).is_file()
