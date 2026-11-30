# Stage 5 — Presentation

**Status:** implemented and verified against Ren'Py **8.5.3.26051504**. Stage 4 remains passing.

## Scope

Stage 5 gives the generated game a presentation layer and gives the studio a way to author it:

- theme tokens for colour, typography, motion, audio, and accessibility;
- themed dialogue, choice, HUD, journal, inventory, bonds, map, endings, accessibility, save/load, preferences, and main-menu screens;
- fullscreen location and scene backgrounds;
- layered sprites with expression and prop groups, defaults, positions, and zoom;
- per-line sprite cues and sounds, plus music, ambience, and sound effects;
- scene and step transitions with a reduced-motion override;
- imported image, audio, and font assets with hashes, dimensions, references, and build copying.

Stage 5 is a working slice, not full Ren'Py coverage. Video, authored ATL animation, shaders, live in-editor preview, and packaging installers remain out of scope.

## Theme model

Theme source is `theme.json` at the project root. It is validated with `owvn.theme` and exported as a JSON Schema. The default theme is **Harbor Dusk**.

| Group | Fields | Meaning |
| --- | --- | --- |
| Identity | `name`, `menuBackground` | Display name and optional menu image path inside `assets/`. |
| Colours | `background`, `surface`, `surfaceAlt`, `surfaceHover`, `text`, `muted`, `accent`, `accentText`, `success`, `danger`, `overlay` | Eleven hex colours. `overlay` may be `#rrggbbaa`. |
| Typography | `bodySize`, `nameSize`, `headingSize`, `smallSize`, `lineSpacing`, `defaultScale`, `maxScale`, `font` | Pixel sizes are validated per role (12–120 overall), line spacing is 1.0–3.0, `defaultScale` is 0.8–2.0 and may not exceed `maxScale` (1.0–2.5). `font` is an optional font asset path. |
| Motion | `sceneTransition`, `dialogueTransition`, `menuTransition`, `transitionDuration` | One of `none`, `fade`, `dissolve`, `pixellate`, `wipeleft`, `wiperight`, `move`. Duration is 0–3 seconds. |
| Audio | `musicVolume`, `sfxVolume`, `voiceVolume`, `fadeSeconds` | Mixer defaults (0–1) and the default loop fade (0–10 seconds). |
| Accessibility | `allowHighContrast`, `defaultHighContrast`, `allowReducedMotion`, `defaultReducedMotion`, `contentNotes` | Allow-gates for the two toggles, their initial defaults, and optional content notes. |

Saving a theme validates it, increments the project content version, and writes `theme.json`. A missing theme file is created from defaults on load.

### Generated presentation definitions

`game/owvn_generated/05_assets.rpy` defines:

- `owvn_font`: the authored font, or `DejaVuSans.ttf` when no font is set;
- `owvn_menu_background`: the authored menu image, or a `Solid` of the background colour;
- `owvn_bg_<location>` for every location, with a solid fallback;
- `owvn_scene_bg_<scene>` for scenes that author a background;
- `layeredimage owvn_sprite_<id>` and `transform owvn_sprite_<id>_pos` for every sprite.

Asset paths in generated Ren'Py are rooted at `assets/` (for example `assets/images/harbor.png`). Authored JSON uses paths relative to `assets/`, without that prefix. The compiler tolerates an explicit leading `assets/` prefix and normalises it.

## Theme-driven screens

`framework/runtime/20_screens.rpy` supplies:

- `say` with a themed window, speaker colour, and scaled body text;
- `choice` with scaled captions;
- `quick_menu`, `owvn_hud`, journal, inventory, bonds, map, history, endings, and the ending card;
- `owvn_accessibility` with text scale, high contrast, reduced motion, and content notes;
- `main_menu` with the themed background and fullscreen transform;
- save/load file slots, preferences, confirm, notify, and input screens.

`screen choice` is supplied by the runtime because a project may not otherwise define it. Text on generated screens goes through `owvn_text_size()` and colours through `owvn_color()`/`owvn_rgba()`, so text scale and high contrast apply without regenerating content.

### Accessibility state

Player preferences are persistent and independent of saved games:

```python
persistent.owvn_text_scale
persistent.owvn_high_contrast
persistent.owvn_reduced_motion
```

- Text scale is clamped to `0.8`–`maxScale`; the Default button restores the theme's `defaultScale`.
- `allowHighContrast`/`allowReducedMotion` hide the corresponding toggle and force the feature off when false. Both default to true.
- High contrast substitutes a fixed high-visibility palette for the theme colours.
- Reduced motion returns `None` from `owvn_transition()`, so scene, step, and menu transitions become cuts. Ren'Py's test command also disables transitions; queuing transitions during automated tests caused recursion in the test runner.
- Content notes are shown in the accessibility screen when authored.

### Fullscreen backgrounds

The runtime transform:

```renpy
transform owvn_fullscreen:
    xpos 0
    ypos 0
    fit "cover"
```

is attached to location, scene, and menu backgrounds. Before this fix, a native-size background rendered at its default position with a checkerboard around it. `fit "cover"` fills the screen and crops overflow at a different aspect ratio.

## Sprite model

Sprite source lives in `content/sprites/*.json` and uses `owvn.sprite`.

| Field | Meaning |
| --- | --- |
| `character` | Authored character ID. |
| `base` | Optional base image path. |
| `layers` | Ordered groups such as `face` or `prop`; each has an ID and attributes. |
| `layers[].attributes[].image` | Image path for that attribute. |
| `layers[].attributes[].default` | Default attribute for the group. At most one per group. |
| `position` | `left`, `center`, or `right`; generated transforms use `xalign` 0.12, 0.5, or 0.88. |
| `zoom` | 0.1–3.0, applied by the generated transform. |

Attribute IDs must be unique across the whole sprite. If a group has no default, the compiler marks its first attribute as `default`; the runtime applies the same rule. A show cue without attributes applies every group default.

Dialogue nodes carry an optional `sprite` cue:

```json
"sprite": { "sprite": "mara_harbor", "action": "show", "attributes": ["happy", "lantern"] }
```

`action: "hide"` hides only that sprite's tag and rejects attributes. A later show reuses the tag, so expressions swap without stacking duplicate images.

The sample uses a transparent `none` prop attribute so the lantern is optional. The base, face, and prop images are ordinary PNGs; the pipeline does not generate transparency masks.

## Audio

| Authored field | Runtime result |
| --- | --- |
| `Location.music`, `Location.ambience` | Loop on the `music`/`ambience` channels when entering the location. |
| `Scene.music`, `Scene.ambience` | Override the location audio when the scene begins. |
| `Character.voice` | Available for voice lines; the sample does not use voice assets. |
| `DialogueNode.sound` | One-shot sound before the line is shown. |
| `Effect(type="play_music", asset=...)` | Loop music with the theme fade. |
| `Effect(type="play_sound", asset=...)` | One-shot sound effect. |
| `Effect(type="stop_music")` | Stop the music channel with the theme fade. |

The `ambience` channel is registered on the `sfx` mixer. Theme volumes become `config.default_music_volume`, `config.default_sfx_volume`, and `config.default_voice_volume`. Volume preferences remain native Ren'Py preferences.

## Transitions

Scene transitions are applied by `owvn_present_scene()` when the scene starts. Step transitions are emitted after `owvn_scene_step()` and before the step's dialogue. Authored names map to:

| Name | Ren'Py transition |
| --- | --- |
| `none` | no transition |
| `fade`, `dissolve` | `Dissolve(duration)` |
| `pixellate` | `Pixellate(duration)` |
| `wipeleft`, `wiperight`, `move` | native wipe/move transitions |

`transitionDuration` controls the timed transitions. Reduced motion and test mode suppress all of them.

## Asset pipeline

`assets/registry.json` is the asset index (`owvn.assets`). An imported file gets:

- a stable slug ID, with `_2`, `_3`, ... on collisions;
- a flattened path under `assets/images`, `assets/audio`, `assets/fonts`, or `assets/other`;
- a SHA-256 hash, byte size, MIME type, import timestamp, optional dimensions, tags, and description.

Import rules:

- an identical SHA-256 is idempotent and returns the existing record;
- a different file with the same name keeps its extension and becomes `stem_2.ext`;
- image dimensions are read for PNG, GIF, JPEG, and WebP up to 512 MB;
- kind can be inferred from the extension or supplied explicitly;
- removing an asset is blocked with `asset.in_use` while a theme, character, location, item, scene, dialogue sound, effect, or sprite references its path.

`owvn compile` copies the project's `assets/` tree into `build/<profile>/game/assets/`. Studio previews read the registered file and return a data URL; images only, with an 8 MB preview limit. There is no thumbnail store or transformation step.

## Studio

The **Presentation** view has two tabs:

- **Theme**: identity, menu background, eleven colour tokens, typography, transitions, mixer defaults, and accessibility/content notes. **Save theme** validates and persists through `theme.save`; **Reset** restores the last snapshot.
- **Assets**: import a file, preview images, filter by kind, reveal a file, and remove an unused asset.

Sprite records are edited in the existing **Sprites** content workspace and compiled into layered images. The Presentation view is not a live game renderer.

## JSON-RPC

Stage 5 adds or extends:

- `theme.save` — validate and persist a full theme;
- `asset.import` — copy and register an asset, then return `{asset, snapshot}`;
- `asset.preview` — return `{id, mime, dataUrl}` for a registered image;
- `asset.delete` — remove an asset, blocked while referenced;
- project snapshots now include `theme`, `assets`, and the `themeName`/asset summary fields.

CLI equivalents: `owvn asset import`, `owvn asset list`, and `owvn asset remove`.

## Schemas and ownership

Seventeen schema documents are exported, including `theme`, `assets`, and `sprite`. `theme.json` and `assets/registry.json` are source records. Generated `.rpy` files keep the standard ownership header and hash checks; `owvn compile --force` is still required after a hand edit.

## Verification

Verification performed on Windows with Ren'Py 8.5.3.26051504:

- `owvn validate examples/harbor`: passes with 1 character, 2 locations, 1 variable, 3 dialogues, 1 event, 1 scene, 1 ending, 1 schedule, 1 encounter, 1 quest, 1 item, 1 relationship, 1 sprite, **Harbor Nocturne**, **14 assets** (10 images, 3 audio, 1 font), no warnings.
- `owvn compile examples/harbor --force`: 47 files, content hash `6f419f59261407285e333227e1d0713500cef49034400b4cb9a537787640079a`.
- Ren'Py lint: PASS. Report: 8 dialogue blocks, 51 words, 3 images, 20 screens.
- Ren'Py test suites: `owvn_foundation` PASS (6 assertions), `owvn_progression` PASS (17), `owvn_story` PASS (2), `owvn_world` PASS (12), `owvn_presentation` PASS (7), `owvn_ui` PASS (smoke; 0 explicit assertions).
- Pytest: **120 passed** (118 unit + 2 real-SDK integration). The integration gate lints and runs all six suites, including `owvn_presentation`.
- Studio: `npm run build` passes typecheck, Vite, and Electron compilation. A CDP smoke capture opened the sample, showed **14 assets**, verified `surfaceAlt` `#172839` and body size 29, changed body size to 30, saved, and re-read 30 from a temporary copy's `theme.json`.

Visual checks confirmed a fullscreen harbor background, menu background, themed say box/HUD, and a layered Mara sprite with an optional lantern. Temporary captures and probe projects are not part of the repository.

## Key files

- `packages/core/src/owvn_core/models.py` — theme, asset, sprite, and presentation fields;
- `packages/core/src/owvn_core/store.py` — theme/asset records and reference-guarded deletion;
- `packages/core/src/owvn_core/assets.py` — import, hashing, dimensions, uniqueness, removal;
- `packages/core/src/owvn_core/compiler.py` — `05_assets.rpy`, cues, audio/effects, tests;
- `framework/runtime/00_content.rpy` — loads theme, assets, and sprites into `owvn_content`;
- `framework/runtime/05_presentation.rpy` — theme helpers, audio, transitions, sprites, fullscreen;
- `framework/runtime/20_screens.rpy` — themed screens and accessibility;
- `apps/studio/src/components/PresentationView.tsx` — theme and asset editor;
- `examples/harbor/theme.json` and `examples/harbor/content/sprites/mara_harbor.json` — sample presentation.

## Known limits

- Sprites are static layer groups; there is no animation/ATL editor or runtime animation cue.
- The theme editor is token-based with no live game preview, contrast checker, or background focal point.
- `fit "cover"` crops backgrounds at aspect mismatch; no per-image `fit` or focus setting is authored.
- Asset import is copy-only: no resizing, compression, transcoding, thumbnail cache, or `.rpa` packing. Audio playability depends on the external SDK's codecs.
- The studio previews images only; it does not preview audio, fonts, or layered sprite composition.
- The generated tests cover state and presentation wiring; they are not pixel-level visual regression tests.
- Voice assets and a voice playback UI are modelled but not demonstrated by the sample.
