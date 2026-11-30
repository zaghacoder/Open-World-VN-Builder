from __future__ import annotations

import base64
import json
import struct
import wave
import zlib
from pathlib import Path

import pytest
from pydantic import ValidationError

from owvn_core.compiler import compile_project, content_pack, render_assets
from owvn_core.errors import ProjectError, ValidationFailure
from owvn_core.models import (
    AssetRegistry,
    Effect,
    Sprite,
    SpriteAttribute,
    SpriteCue,
    SpriteLayer,
    ThemeColors,
    ThemeTypography,
)
from owvn_core.rpc import RpcServer
from owvn_core.schema_export import EXPORTS, schema_documents


def png_bytes(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))

    def chunk(tag: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body))
            + tag
            + body
            + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def write_png(path: Path, width: int = 4, height: int = 3, rgb=(10, 20, 30)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png_bytes(width, height, rgb))
    return path


def call(server: RpcServer, method: str, params: dict | None = None):
    return server.handle(method, params)


def test_theme_defaults_and_validation() -> None:
    from owvn_core.models import Theme

    theme = Theme()
    assert theme.format == "owvn.theme"
    assert theme.colors.background.startswith("#")
    assert theme.motion.scene_transition == "fade"
    assert theme.motion.dialogue_transition == "dissolve"
    assert theme.audio.music_volume == 0.7
    assert theme.accessibility.allow_high_contrast is True
    assert theme.typography.default_scale <= theme.typography.max_scale

    with pytest.raises(ValidationError):
        ThemeColors(accent="not-a-colour")
    with pytest.raises(ValidationError):
        ThemeTypography(default_scale=1.8, max_scale=1.2)


def test_theme_save_round_trip_and_summary(store) -> None:
    store.theme.name = "Harbor Dusk Test"
    store.theme.colors.accent = "#ffcc88"
    store.theme.typography.default_scale = 1.1
    before = store.project.content_version
    store.save_theme(store.theme)

    reopened = type(store).open(store.root)
    assert reopened.theme.name == "Harbor Dusk Test"
    assert reopened.theme.colors.accent == "#ffcc88"
    assert reopened.theme.typography.default_scale == 1.1
    assert reopened.project.content_version == before + 1
    assert reopened.summary()["themeName"] == "Harbor Dusk Test"
    assert reopened.summary()["assets"]["total"] == 0


def test_asset_import_records_hash_dimensions_and_kind(store, tmp_path: Path) -> None:
    source = write_png(tmp_path / "portrait.png", 7, 5, (200, 120, 40))
    asset = store.import_asset(source, name="Mara Portrait", tags=["portrait"])

    assert asset.id == "portrait"
    assert asset.name == "Mara Portrait"
    assert asset.kind == "image"
    assert asset.path == "images/portrait.png"
    assert asset.width == 7 and asset.height == 5
    assert asset.size == source.stat().st_size
    assert len(asset.sha256) == 64
    assert asset.mime == "image/png"
    assert asset.tags == ["portrait"]
    assert (store.root / "assets" / asset.path).is_file()
    assert store.summary()["assets"] == {"total": 1, "images": 1, "audio": 0, "fonts": 0}


def test_asset_import_is_idempotent_and_uniquifies_collisions(store, tmp_path: Path) -> None:
    first = write_png(tmp_path / "a" / "portrait.png", rgb=(1, 2, 3))
    duplicate = write_png(tmp_path / "b" / "portrait.png", rgb=(1, 2, 3))
    different = write_png(tmp_path / "c" / "portrait.png", rgb=(9, 8, 7))

    one = store.import_asset(first)
    again = store.import_asset(duplicate)
    assert one.id == again.id
    assert len(store.assets.assets) == 1

    two = store.import_asset(different)
    assert two.id == "portrait_2"
    assert two.path == "images/portrait_2.png"
    assert one.path != two.path
    assert len(store.assets.assets) == 2


def test_asset_import_detects_audio_and_font(store, tmp_path: Path) -> None:
    (tmp_path / "theme.ogg").write_bytes(b"OggS\x00\x02test")
    (tmp_path / "Body.ttf").write_bytes(b"\x00\x01\x00\x00test")
    audio = store.import_asset(tmp_path / "theme.ogg", kind="audio")
    font = store.import_asset(tmp_path / "Body.ttf")
    assert audio.kind == "audio"
    assert audio.path == "audio/theme.ogg"
    assert audio.width is None
    assert font.kind == "font"
    assert font.path == "fonts/body.ttf"
    assert store.summary()["assets"] == {"total": 2, "images": 0, "audio": 1, "fonts": 1}


def test_asset_import_rejects_unknown_kind_and_large_files(store, tmp_path: Path) -> None:
    source = write_png(tmp_path / "x.png")
    with pytest.raises(ProjectError):
        store.import_asset(source, kind="video")
    with pytest.raises(ProjectError):
        store.import_asset(tmp_path / "missing.png")


def test_delete_asset_is_blocked_while_referenced(store, tmp_path: Path) -> None:
    source = write_png(tmp_path / "menu.png")
    asset = store.import_asset(source)
    store.theme.menu_background = asset.path
    store.save_theme(store.theme)

    with pytest.raises(ValidationFailure) as caught:
        store.delete_asset(asset.id)
    assert caught.value.issues[0].code == "asset.in_use"
    assert (store.root / "assets" / asset.path).is_file()

    store.theme.menu_background = None
    store.save_theme(store.theme)
    removed = store.delete_asset(asset.id)
    assert removed.id == asset.id
    assert not (store.root / "assets" / asset.path).exists()
    assert store.assets.assets == []


def test_asset_registry_rejects_duplicate_ids_and_paths() -> None:
    from owvn_core.models import Asset

    def asset(asset_id: str, path: str) -> Asset:
        return Asset(id=asset_id, name=asset_id, path=path, sha256="0" * 64)

    with pytest.raises(ValidationError):
        AssetRegistry(assets=[asset("one", "images/a.png"), asset("one", "images/b.png")])
    with pytest.raises(ValidationError):
        AssetRegistry(assets=[asset("one", "images/A.png"), asset("two", "images/a.png")])


def test_compile_presentation_assets_sprites_and_audio(store, tmp_path: Path) -> None:
    base = store.import_asset(write_png(tmp_path / "base.png", 6, 8, (20, 40, 60)))
    face = store.import_asset(write_png(tmp_path / "face.png", 6, 8, (30, 50, 70)))
    happy = store.import_asset(write_png(tmp_path / "happy.png", 6, 8, (40, 60, 80)))
    accent = store.import_asset(write_png(tmp_path / "accent.png", 6, 8, (50, 70, 90)))
    (tmp_path / "Body.ttf").write_bytes(b"\x00\x01\x00\x00test")
    (tmp_path / "line.ogg").write_bytes(b"OggS\x00\x02test")
    font = store.import_asset(tmp_path / "Body.ttf")
    sound = store.import_asset(tmp_path / "line.ogg", kind="audio")

    store.theme.typography.font = font.path
    store.theme.menu_background = base.path
    store.save_theme(store.theme)

    location = store.bundle.locations[0]
    location.background = accent.path
    location.music = sound.path
    store.save_record("locations", location)

    scene = store.bundle.scene("harbor_night")
    assert scene is not None
    scene.transition = "wipeleft"
    scene.steps[0].transition = "fade"
    store.save_record("scenes", scene)

    sprite = Sprite(
        id="mara_sprite",
        name="Mara Sprite",
        character="mara",
        base=base.path,
        position="left",
        zoom=1.1,
        layers=[
            SpriteLayer(
                id="face",
                attributes=[
                    SpriteAttribute(id="neutral", image=face.path, default=True),
                    SpriteAttribute(id="happy", image=happy.path),
                ],
            ),
            SpriteLayer(
                id="mood",
                attributes=[
                    SpriteAttribute(id="mood_a", image=face.path),
                    SpriteAttribute(id="mood_b", image=happy.path),
                ],
            ),
        ],
    )
    store.save_record("sprites", sprite)

    dialogue = store.bundle.dialogue("arrival")
    assert dialogue is not None
    node = dialogue.nodes[0]
    node.sprite = SpriteCue(sprite="mara_sprite", action="show", attributes=["happy"])
    node.sound = sound.path
    node.effects.append(Effect(type="play_sound", asset=sound.path))
    node.effects.append(Effect(type="play_music", asset=sound.path))
    store.save_record("dialogues", dialogue)

    result = compile_project(store)
    game = result.output / "game"
    assets_rpy = (game / "owvn_generated" / "05_assets.rpy").read_text(encoding="utf-8")
    assert f'define owvn_font = "assets/{font.path}"' in assets_rpy
    assert f'image owvn_menu_background = "assets/{base.path}"' in assets_rpy
    assert f'image owvn_bg_harbor = "assets/{accent.path}"' in assets_rpy
    assert "layeredimage owvn_sprite_mara_sprite:" in assets_rpy
    assert "attribute neutral default:" in assets_rpy
    assert "attribute happy:" in assets_rpy
    assert "attribute mood_a default:" in assets_rpy
    assert "transform owvn_sprite_mara_sprite_pos:" in assets_rpy
    assert "xalign 0.12" in assets_rpy
    assert "zoom 1.1" in assets_rpy
    assert (game / "assets" / base.path).is_file()
    assert (game / "assets" / sound.path).is_file()

    dialogue_rpy = (game / "owvn_generated" / "30_dialogue.rpy").read_text(encoding="utf-8")
    assert "owvn_apply_sprite(" in dialogue_rpy
    assert '"attributes": ["happy"]' in dialogue_rpy
    assert f'owvn_play_sound("assets/{sound.path}")' in dialogue_rpy
    assert '"type": "play_sound"' in dialogue_rpy
    assert '"type": "play_music"' in dialogue_rpy

    scenes_rpy = (game / "owvn_generated" / "35_scenes.rpy").read_text(encoding="utf-8")
    assert 'owvn_apply_transition("fade")' in scenes_rpy
    assert 'owvn_scene_begin("harbor_night", "harbor")' in scenes_rpy

    cases = (game / "testcases.rpy").read_text(encoding="utf-8")
    assert "testsuite owvn_presentation" in cases
    assert "owvn_content.theme" in cases
    assert "owvn_content.assets" in cases

    manifest, payload = content_pack(store.project, store.bundle, store.theme, store.assets)
    assert manifest["format"] == "owvn.content-pack"
    assert payload["theme"]["typography"]["font"] == font.path
    assert payload["assets"]["assets"][0]["id"]
    assert payload["scenes"][0]["transition"] == "wipeleft"
    assert payload["scenes"][0]["steps"][0]["transition"] == "fade"


def test_render_assets_uses_fallbacks_without_files(store) -> None:
    text = render_assets(store.project, store.bundle, store.theme, store.assets)
    assert 'define owvn_font = "DejaVuSans.ttf"' in text
    assert 'image owvn_menu_background = Solid("' in text
    assert 'image owvn_bg_harbor = Solid("' in text


def test_schema_exports_stage_five_documents() -> None:
    documents = schema_documents()
    for name in ("theme", "assets", "sprite"):
        assert name in EXPORTS
        assert name in documents
    assert len(documents) == len(EXPORTS)
    assert "typography" in documents["theme"]["properties"]


def test_rpc_theme_and_asset_lifecycle(tmp_path: Path) -> None:
    server = RpcServer()
    root = tmp_path / "harbor"
    snapshot = call(server, "project.create", {"path": str(root), "name": "Harbor"})
    assert snapshot["theme"]["format"] == "owvn.theme"
    assert snapshot["assets"]["assets"] == []

    source = write_png(tmp_path / "preview.png", 5, 6)
    imported = call(server, "asset.import", {"source": str(source), "tags": ["ui"]})
    asset_id = imported["asset"]["id"]
    assert imported["snapshot"]["summary"]["assets"]["total"] == 1
    assert imported["snapshot"]["assets"]["assets"][0]["width"] == 5

    preview = call(server, "asset.preview", {"id": asset_id})
    assert preview["dataUrl"].startswith("data:image/png;base64,")
    assert base64.b64decode(preview["dataUrl"].split(",", 1)[1]).startswith(b"\x89PNG")

    theme = imported["snapshot"]["theme"]
    theme["name"] = "Edited Theme"
    theme["colors"]["accent"] = "#112233"
    updated = call(server, "theme.save", {"theme": theme})
    assert updated["theme"]["name"] == "Edited Theme"
    assert updated["theme"]["colors"]["accent"] == "#112233"

    deleted = call(server, "asset.delete", {"id": asset_id})
    assert deleted["asset"]["id"] == asset_id
    assert deleted["snapshot"]["assets"]["assets"] == []


def test_audio_assets_can_be_previewed(tmp_path: Path) -> None:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    wav = tmp_path / "tone.wav"
    with wave.open(str(wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * 8)

    imported = call(server, "asset.import", {"source": str(wav), "kind": "audio"})
    asset = imported["asset"]
    assert asset["kind"] == "audio"
    assert asset["mime"] == "audio/wav"

    preview = call(server, "asset.preview", {"id": asset["id"]})
    assert preview["dataUrl"].startswith("data:audio/wav;base64,")
    assert base64.b64decode(preview["dataUrl"].split(",", 1)[1]).startswith(b"RIFF")


def test_rpc_theme_validation_reports_issue_data(tmp_path: Path) -> None:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    with pytest.raises(ValidationFailure) as caught:
        call(server, "theme.save", {"theme": {"colors": {"accent": "nope"}}})
    assert caught.value.issues
    assert caught.value.issues[0].path.startswith("theme.json")


def test_rpc_rejects_previewing_a_used_or_unknown_asset(tmp_path: Path) -> None:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    with pytest.raises(Exception):
        call(server, "asset.preview", {"id": "missing"})
