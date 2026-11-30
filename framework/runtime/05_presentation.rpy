transform owvn_fullscreen:
    xpos 0
    ypos 0
    fit "cover"

init -60 python:
    _OWVN_HIGH_CONTRAST = {
        "background": "#000000",
        "surface": "#080808",
        "surfaceAlt": "#161616",
        "surfaceHover": "#303030",
        "text": "#ffffff",
        "muted": "#e2e2e2",
        "accent": "#ffe66d",
        "accentText": "#000000",
        "success": "#b8f5c5",
        "danger": "#ffb0b0",
        "overlay": "#000000ee",
    }

    renpy.music.register_channel("ambience", mixer="sfx", loop=True)

    def _owvn_theme():
        return owvn_content.theme or {}

    def owvn_allow_high_contrast():
        return bool((_owvn_theme().get("accessibility") or {}).get("allowHighContrast", True))

    def owvn_allow_reduced_motion():
        return bool((_owvn_theme().get("accessibility") or {}).get("allowReducedMotion", True))

    def owvn_high_contrast():
        if not owvn_allow_high_contrast():
            return False
        value = getattr(persistent, "owvn_high_contrast", None)
        if value is None:
            return bool((_owvn_theme().get("accessibility") or {}).get("defaultHighContrast", False))
        return bool(value)

    def owvn_reduced_motion():
        if not owvn_allow_reduced_motion():
            return False
        value = getattr(persistent, "owvn_reduced_motion", None)
        if value is None:
            return bool((_owvn_theme().get("accessibility") or {}).get("defaultReducedMotion", False))
        return bool(value)

    def owvn_text_scale():
        typography = _owvn_theme().get("typography") or {}
        default = float(typography.get("defaultScale", 1.0))
        maximum = float(typography.get("maxScale", 1.5))
        value = getattr(persistent, "owvn_text_scale", None)
        if value is None:
            return max(0.8, min(maximum, default))
        try:
            return max(0.8, min(maximum, float(value)))
        except (TypeError, ValueError):
            return default

    def owvn_text_size(base):
        return max(10, int(round(float(base) * owvn_text_scale())))

    def owvn_color(name, fallback="#e8edf5"):
        colors = _owvn_theme().get("colors") or {}
        if owvn_high_contrast() and name in _OWVN_HIGH_CONTRAST:
            return _OWVN_HIGH_CONTRAST[name]
        return colors.get(name, fallback)

    def owvn_rgba(name, alpha="ff", fallback="#10131a"):
        color = owvn_color(name, fallback)
        if len(color) == 9:
            return color
        return color + alpha

    def owvn_text_scale_set(value):
        typography = _owvn_theme().get("typography") or {}
        maximum = float(typography.get("maxScale", 1.5))
        persistent.owvn_text_scale = max(0.8, min(maximum, float(value)))
        renpy.restart_interaction()

    def owvn_high_contrast_set(value):
        persistent.owvn_high_contrast = bool(value)
        renpy.restart_interaction()

    def owvn_reduced_motion_set(value):
        persistent.owvn_reduced_motion = bool(value)
        renpy.restart_interaction()

    def owvn_ensure_accessibility():
        accessibility = _owvn_theme().get("accessibility") or {}
        typography = _owvn_theme().get("typography") or {}
        if getattr(persistent, "owvn_text_scale", None) is None:
            persistent.owvn_text_scale = float(typography.get("defaultScale", 1.0))
        if getattr(persistent, "owvn_high_contrast", None) is None:
            persistent.owvn_high_contrast = bool(accessibility.get("defaultHighContrast", False))
        if getattr(persistent, "owvn_reduced_motion", None) is None:
            persistent.owvn_reduced_motion = bool(accessibility.get("defaultReducedMotion", False))

    def owvn_audio_enabled():
        return not getattr(persistent, "owvn_mute_audio", False)

    def owvn_asset_path(path):
        if not path:
            return path
        normalized = path.replace("\\", "/")
        if normalized.startswith("assets/"):
            return normalized
        return "assets/" + normalized

    def owvn_play_music(path, fade=None):
        if not path or not owvn_audio_enabled():
            return
        audio = _owvn_theme().get("audio") or {}
        duration = float(fade if fade is not None else audio.get("fadeSeconds", 1.0))
        renpy.music.play(
            owvn_asset_path(path),
            channel="music",
            loop=True,
            fadeout=duration,
            fadein=duration,
            if_changed=True,
        )

    def owvn_play_ambience(path, fade=None):
        if not path or not owvn_audio_enabled():
            return
        audio = _owvn_theme().get("audio") or {}
        duration = float(fade if fade is not None else audio.get("fadeSeconds", 1.0))
        renpy.music.play(
            owvn_asset_path(path),
            channel="ambience",
            loop=True,
            fadeout=duration,
            fadein=duration,
            if_changed=True,
        )

    def owvn_stop_music(fade=None):
        audio = _owvn_theme().get("audio") or {}
        duration = float(fade if fade is not None else audio.get("fadeSeconds", 1.0))
        renpy.music.stop(channel="music", fadeout=duration)

    def owvn_play_sound(path):
        if not path or not owvn_audio_enabled():
            return
        renpy.sound.play(owvn_asset_path(path))

    def owvn_test_mode():
        return getattr(renpy.game.args, "command", None) == "test"

    def owvn_transition(kind=None):
        if owvn_reduced_motion() or owvn_test_mode():
            return None
        motion = _owvn_theme().get("motion") or {}
        name = kind or motion.get("sceneTransition", "fade")
        if name in (None, "none"):
            return None
        duration = float(motion.get("transitionDuration", 0.35))
        if name == "fade":
            return Dissolve(duration)
        if name == "dissolve":
            return Dissolve(duration)
        if name == "pixellate":
            return Pixellate(duration)
        if name == "wipeleft":
            return wipeleft
        if name == "wiperight":
            return wiperight
        if name == "move":
            return move
        return Dissolve(duration)

    def owvn_apply_transition(kind=None):
        transition = owvn_transition(kind)
        if transition is not None:
            renpy.transition(transition, layer="master")

    def _owvn_sprite_definition(sprite_id):
        for sprite in owvn_content.sprites:
            if sprite["id"] == sprite_id:
                return sprite
        return None

    def owvn_sprite_attributes(sprite_id):
        sprite = _owvn_sprite_definition(sprite_id)
        if not sprite:
            return []
        return [
            attribute["id"]
            for layer in sprite.get("layers", [])
            for attribute in layer.get("attributes", [])
        ]

    def owvn_default_sprite_attributes(sprite_id):
        sprite = _owvn_sprite_definition(sprite_id)
        if not sprite:
            return []
        chosen = []
        for layer in sprite.get("layers", []):
            attributes = layer.get("attributes", [])
            if not attributes:
                continue
            default = next((item for item in attributes if item.get("default")), attributes[0])
            chosen.append(default["id"])
        return chosen

    def owvn_apply_sprite(cue):
        sprite_id = cue.get("sprite") if isinstance(cue, dict) else None
        if not sprite_id or not _owvn_sprite_definition(sprite_id):
            return
        tag = "owvn_sprite_" + sprite_id
        if (cue.get("action") or "show") == "hide":
            renpy.hide(tag)
            return
        attributes = cue.get("attributes") or owvn_default_sprite_attributes(sprite_id)
        name = " ".join([tag] + list(attributes))
        transform = globals().get("owvn_sprite_" + sprite_id + "_pos")
        renpy.show(name, at_list=[transform] if transform is not None else [], tag=tag)

    def owvn_clear_stage():
        renpy.scene()

    def _owvn_scene_audio(scene):
        music = scene.get("music")
        ambience = scene.get("ambience")
        if music:
            owvn_play_music(music)
        if ambience:
            owvn_play_ambience(ambience)

    def owvn_place_audio(location_id):
        location = _owvn_location_definition(location_id)
        if not location:
            return
        if location.get("music"):
            owvn_play_music(location["music"])
        if location.get("ambience"):
            owvn_play_ambience(location["ambience"])

    def owvn_enter_location(location_id=None, transition=None, background=None):
        location_id = location_id or owvn_state.get("location")
        if not location_id:
            return
        displayable = background or ("owvn_bg_" + location_id)
        owvn_clear_stage()
        renpy.show(displayable, tag="bg", at_list=[owvn_fullscreen])
        owvn_place_audio(location_id)
        owvn_apply_transition(transition)

    def owvn_present_scene(scene_id, location_id=None):
        scene = next((item for item in owvn_content.scenes if item["id"] == scene_id), None)
        if not scene:
            owvn_enter_location(location_id)
            return
        background = "owvn_scene_bg_" + scene_id if scene.get("background") else None
        owvn_enter_location(location_id, scene.get("transition"), background)
        _owvn_scene_audio(scene)

    def owvn_apply_scene_audio(scene_id):
        scene = next((item for item in owvn_content.scenes if item["id"] == scene_id), None)
        if scene:
            _owvn_scene_audio(scene)

    config.default_music_volume = float((_owvn_theme().get("audio") or {}).get("musicVolume", 0.7))
    config.default_sfx_volume = float((_owvn_theme().get("audio") or {}).get("sfxVolume", 0.8))
    config.default_voice_volume = float((_owvn_theme().get("audio") or {}).get("voiceVolume", 0.9))


