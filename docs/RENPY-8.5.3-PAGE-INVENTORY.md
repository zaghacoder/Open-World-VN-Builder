# Ren'Py 8.5.3 Documentation Coverage Checklist

**Purpose:** prove that behavior claims are checked against the exact locally bundled 8.5.3 docs, not the current website. **Inventory:** 111 pages under `D:\Descargas\Descargas\renpy-8.5.3-sdk\doc\`.

**Status legend:** `[x]` targeted verification completed; `[ ]` inventoried but not yet verified for the new product. Completing every page is an exit criterion for the subsystem that depends on it; this work is still in progress and no full-coverage claim is made. Pages irrelevant to the framework (e.g. Android packaging) are marked N/A with a reason in the subsystem review, not silently skipped.

## Page inventory

| # | File | Title | Read |
|---|---|---|---|
| 1 | `3dstage.html` | 3D Stage | [ ] |
| 2 | `achievement.html` | Achievements | [ ] |
| 3 | `android-packaging.html` | Android Packaging | [ ] |
| 4 | `android.html` | Android | [ ] |
| 5 | `atl.html` | <no title> | [ ] |
| 6 | `audio.html` | Audio | [ ] |
| 7 | `audio_filters.html` | Audio Filters | [ ] |
| 8 | `bubble.html` | Speech Bubbles | [ ] |
| 9 | `build.html` | Building Distributions | [ ] |
| 10 | `cdd.html` | Creator-Defined Displayables | [ ] |
| 11 | `cds.html` | Creator-Defined Statements | [ ] |
| 12 | `changelog.html` | Changelog (Ren'Py 7.x-) | [ ] |
| 13 | `changelog6.html` | Changelog (Ren'Py 6.11 - 6.99) | [ ] |
| 14 | `character_callbacks.html` | Character Callbacks | [ ] |
| 15 | `chromeos.html` | Chrome OS/Chromebook | [ ] |
| 16 | `cli.html` | Command Line Interface | [x] |
| 17 | `color_class.html` | Color Class | [ ] |
| 18 | `conditional.html` | Conditional Statements | [ ] |
| 19 | `config.html` | Configuration Variables | [x] |
| 20 | `credits.html` | Credits | [ ] |
| 21 | `custom_text_tags.html` | Custom Text Tags | [ ] |
| 22 | `developer_tools.html` | Developer Tools | [ ] |
| 23 | `dialogue.html` | Dialogue and Narration | [ ] |
| 24 | `director.html` | Interactive Director | [ ] |
| 25 | `display_problems.html` | Dealing With Display Problems | [ ] |
| 26 | `displayables.html` | Displayables | [ ] |
| 27 | `displaying_images.html` | Displaying Images | [ ] |
| 28 | `distributor.html` | Distributor Notes | [ ] |
| 29 | `downloader.html` | Downloader for Large Games on Mobile | [ ] |
| 30 | `drag_drop.html` | Drag and Drop | [ ] |
| 31 | `editor.html` | Text Editor Integration | [ ] |
| 32 | `environment_variables.html` | Environment Variables | [ ] |
| 33 | `fetch.html` | HTTPS/HTTP Fetch | [ ] |
| 34 | `file_python.html` | File Access | [x] |
| 35 | `gesture.html` | Gestures | [ ] |
| 36 | `gui.html` | GUI Customization Guide | [ ] |
| 37 | `gui_advanced.html` | Advanced GUI | [ ] |
| 38 | `history.html` | Dialogue History | [ ] |
| 39 | `iap.html` | In-App Purchasing | [ ] |
| 40 | `im.html` | Image Manipulators | [ ] |
| 41 | `incompatible.html` | Incompatible Changes | [ ] |
| 42 | `index.html` | Welcome to Ren'Py's documentation! | [ ] |
| 43 | `input.html` | Text Input | [ ] |
| 44 | `ios.html` | iOS | [ ] |
| 45 | `keymap.html` | Customizing the Keymap | [ ] |
| 46 | `label.html` | Labels & Control Flow | [ ] |
| 47 | `language_basics.html` | Language Basics | [ ] |
| 48 | `launcher.html` | Launcher | [ ] |
| 49 | `layeredimage.html` | Layered Images | [ ] |
| 50 | `license.html` | License | [ ] |
| 51 | `lifecycle.html` | Lifecycle of a Running Ren'Py Game | [x] |
| 52 | `live2d.html` | Live2D Cubism | [ ] |
| 53 | `matrix.html` | Matrix | [ ] |
| 54 | `matrixcolor.html` | Matrixcolor | [ ] |
| 55 | `menus.html` | In-Game Menus | [x] |
| 56 | `model.html` | Model-Based Rendering | [ ] |
| 57 | `modes.html` | Modes | [ ] |
| 58 | `mouse.html` | Custom Mouse Cursors | [ ] |
| 59 | `movie.html` | Movie | [ ] |
| 60 | `multiple.html` | Multiple Character Dialogue | [ ] |
| 61 | `namespaces.html` | Namespaces | [ ] |
| 62 | `nvl_mode.html` | NVL-Mode Tutorial | [ ] |
| 63 | `other.html` | Other Functions and Variables | [ ] |
| 64 | `persistent.html` | Persistent Data | [ ] |
| 65 | `preferences.html` | Preference Variables | [ ] |
| 66 | `problems.html` | Dealing with Problems | [ ] |
| 67 | `py-function-class-index.html` | Function and Class Index | [ ] |
| 68 | `python.html` | Python Statements | [x] |
| 69 | `quickstart.html` | Quickstart | [ ] |
| 70 | `raspi.html` | Raspberry Pi | [ ] |
| 71 | `ren_py.html` | _ren.py Files - Ren'Py in Python | [ ] |
| 72 | `reserved.html` | Reserved Names | [ ] |
| 73 | `rooms.html` | Image Gallery, Music Room, and Replay Actions | [ ] |
| 74 | `save_load_rollback.html` | Saving, Loading, and Rollback | [x] |
| 75 | `screen_actions.html` | Screen Actions, Values, and Functions | [ ] |
| 76 | `screen_optimization.html` | Screen Language Optimization | [ ] |
| 77 | `screen_python.html` | Screens and Python | [ ] |
| 78 | `screen_special.html` | Special Screen Names | [ ] |
| 79 | `screens.html` | Screens and Screen Language | [x] |
| 80 | `screenshot.html` | Screenshots | [ ] |
| 81 | `security.html` | Security | [ ] |
| 82 | `self_voicing.html` | Self-Voicing | [ ] |
| 83 | `shader_parts.html` | Default Shader Parts | [ ] |
| 84 | `side_image.html` | Side Images | [ ] |
| 85 | `skins.html` | Skins | [ ] |
| 86 | `splashscreen_presplash.html` | Splashscreen and Presplash | [ ] |
| 87 | `sponsors.html` | Ren'Py Development Sponsors | [ ] |
| 88 | `sprites.html` | Sprites | [ ] |
| 89 | `statement_equivalents.html` | Statement Equivalents | [ ] |
| 90 | `std-style-property-index.html` | Style Property Index | [ ] |
| 91 | `std-transform-property-index.html` | Transform Property Index | [ ] |
| 92 | `std-var-index.html` | Variable Index | [ ] |
| 93 | `store_variables.html` | Store Variables | [ ] |
| 94 | `style.html` | Styles | [ ] |
| 95 | `style_properties.html` | Style Properties | [ ] |
| 96 | `template_projects.html` | Template Projects | [ ] |
| 97 | `testcases.html` | Automated Testing | [x] |
| 98 | `text.html` | Text | [ ] |
| 99 | `textshaders.html` | Text Shaders | [ ] |
| 100 | `thequestion.html` | Script of The Question | [ ] |
| 101 | `thequestion_nvl.html` | NVL-mode script for The Question | [ ] |
| 102 | `trans_trans_python.html` | <no title> | [ ] |
| 103 | `transform_properties.html` | Transform Properties | [ ] |
| 104 | `transforms.html` | Transforms | [ ] |
| 105 | `transitions.html` | Transitions | [ ] |
| 106 | `translating_renpy.html` | Translating Ren'Py | [ ] |
| 107 | `translation.html` | Translation | [ ] |
| 108 | `udd.html` | <no title> | [ ] |
| 109 | `updater.html` | HTTPS/HTTP Updater | [ ] |
| 110 | `voice.html` | Voice | [ ] |
| 111 | `web.html` | Web / HTML5 | [ ] |

<!-- COUNT 111 -->
