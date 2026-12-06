from __future__ import annotations

import re
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator


ID_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"
LINE_ID_PATTERN = r"^[a-z][a-z0-9_]{1,127}$"
HEX_COLOR_PATTERN = r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$"
ASSET_PATH_PATTERN = r"^[A-Za-z0-9_./ -]+$"
MAX_CONDITION_DEPTH = 16
MAX_CONDITION_NODES = 256

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
TRANSITIONS = (
    "none",
    "fade",
    "dissolve",
    "pixellate",
    "wipeleft",
    "wiperight",
    "move",
)
TransitionName = Literal[
    "none", "fade", "dissolve", "pixellate", "wipeleft", "wiperight", "move"
]
SPRITE_POSITIONS = ("left", "center", "right")
AssetKind = Literal["image", "audio", "font", "other"]
Weekday = Literal[
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
]
DayPart = Literal["morning", "afternoon", "evening", "night"]


def validate_asset_path(value: str | None) -> str | None:
    if value is None:
        return None
    if value.startswith("/") or value.startswith("\\"):
        raise ValueError("Asset paths must be relative")
    parts = value.replace("\\", "/").split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Asset paths may not contain empty, current, or parent segments")
    return value


def to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(part[:1].upper() + part[1:] for part in rest)


class OWModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True,
    )


class EngineTarget(OWModel):
    name: Literal["renpy"] = "renpy"
    version: Literal["8.5.3"] = "8.5.3"


class Resolution(OWModel):
    width: int = Field(default=1920, ge=640, le=7680)
    height: int = Field(default=1080, ge=360, le=4320)

    @model_validator(mode="after")
    def _ratio_sane(self) -> Resolution:
        if self.width % 2 or self.height % 2:
            raise ValueError("Resolution width and height must be even")
        return self


class ClockSettings(OWModel):
    start_day: int = Field(default=1, ge=1, le=9999)
    start_weekday: Weekday = "monday"
    start_minute: int = Field(default=480, ge=0, le=1439)


class DayCycle(OWModel):
    """Optional native sleep/day boundary controlled by generated runtime."""

    enabled: bool = False
    wake_minute: int = Field(default=420, ge=0, le=1439)
    max_day: int | None = Field(default=None, ge=1, le=9999)
    conditions: "ConditionField" = None
    daily_effects: "list[Effect]" = Field(default_factory=list, max_length=64)
    sleep_effects: "list[Effect]" = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def _wake_before_night(self) -> DayCycle:
        if self.wake_minute >= 24 * 60:
            raise ValueError("Day-cycle wake minute must be before midnight")
        return self


class ProjectSettings(OWModel):
    resolution: Resolution = Field(default_factory=Resolution)
    default_language: str = Field(default="en", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    save_directory: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    developer: bool = True
    history_length: int = Field(default=100, ge=0, le=1000)
    starting_money: int = Field(default=0, ge=0, le=1_000_000_000)
    clock: ClockSettings = Field(default_factory=ClockSettings)
    day_cycle: DayCycle = Field(default_factory=DayCycle)


class ThemeColors(OWModel):
    background: str = Field(default="#0a0e16", pattern=HEX_COLOR_PATTERN)
    surface: str = Field(default="#111827", pattern=HEX_COLOR_PATTERN)
    surface_alt: str = Field(default="#1b2432", pattern=HEX_COLOR_PATTERN)
    surface_hover: str = Field(default="#2b3a50", pattern=HEX_COLOR_PATTERN)
    text: str = Field(default="#e8edf5", pattern=HEX_COLOR_PATTERN)
    muted: str = Field(default="#93a0b3", pattern=HEX_COLOR_PATTERN)
    accent: str = Field(default="#f0c987", pattern=HEX_COLOR_PATTERN)
    accent_text: str = Field(default="#171208", pattern=HEX_COLOR_PATTERN)
    success: str = Field(default="#8fbf9f", pattern=HEX_COLOR_PATTERN)
    danger: str = Field(default="#e08585", pattern=HEX_COLOR_PATTERN)
    overlay: str = Field(default="#070b12e6", pattern=HEX_COLOR_PATTERN)


class ThemeTypography(OWModel):
    body_size: int = Field(default=28, ge=16, le=72)
    name_size: int = Field(default=34, ge=16, le=96)
    heading_size: int = Field(default=40, ge=18, le=120)
    small_size: int = Field(default=18, ge=12, le=48)
    line_spacing: float = Field(default=1.35, ge=1.0, le=3.0)
    default_scale: float = Field(default=1.0, ge=0.8, le=2.0)
    max_scale: float = Field(default=1.5, ge=1.0, le=2.5)
    font: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)

    @field_validator("font")
    @classmethod
    def _font_path(cls, value: str | None) -> str | None:
        return validate_asset_path(value)

    @model_validator(mode="after")
    def _scale_bounds(self) -> ThemeTypography:
        if self.default_scale > self.max_scale:
            raise ValueError("Default text scale cannot exceed the maximum scale")
        return self


class ThemeMotion(OWModel):
    scene_transition: TransitionName = "fade"
    dialogue_transition: TransitionName = "dissolve"
    menu_transition: TransitionName = "dissolve"
    transition_duration: float = Field(default=0.35, ge=0.0, le=3.0)


class ThemeAudio(OWModel):
    music_volume: float = Field(default=0.7, ge=0.0, le=1.0)
    sfx_volume: float = Field(default=0.8, ge=0.0, le=1.0)
    voice_volume: float = Field(default=0.9, ge=0.0, le=1.0)
    fade_seconds: float = Field(default=1.0, ge=0.0, le=10.0)


class ThemeAccessibility(OWModel):
    allow_high_contrast: bool = True
    default_high_contrast: bool = False
    allow_reduced_motion: bool = True
    default_reduced_motion: bool = False
    content_notes: str = Field(default="", max_length=4000)


class Theme(OWModel):
    format: Literal["owvn.theme"] = "owvn.theme"
    format_version: int = Field(default=1, ge=1, le=1)
    name: str = Field(default="Harbor Dusk", min_length=1, max_length=120)
    menu_background: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    colors: ThemeColors = Field(default_factory=ThemeColors)
    typography: ThemeTypography = Field(default_factory=ThemeTypography)
    motion: ThemeMotion = Field(default_factory=ThemeMotion)
    audio: ThemeAudio = Field(default_factory=ThemeAudio)
    accessibility: ThemeAccessibility = Field(default_factory=ThemeAccessibility)

    @field_validator("menu_background")
    @classmethod
    def _menu_background(cls, value: str | None) -> str | None:
        return validate_asset_path(value)


class Asset(OWModel):
    id: str = Field(pattern=ID_PATTERN)
    name: str = Field(min_length=1, max_length=200)
    kind: AssetKind = "image"
    path: str = Field(pattern=ASSET_PATH_PATTERN)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size: int = Field(default=0, ge=0)
    mime: str = Field(default="application/octet-stream", max_length=120)
    width: int | None = Field(default=None, ge=1, le=100000)
    height: int | None = Field(default=None, ge=1, le=100000)
    tags: list[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=4000)
    imported_at: str = Field(default="", max_length=40)

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        return validate_asset_path(value) or value

    @model_validator(mode="after")
    def _dimensions(self) -> Asset:
        if (self.width is None) != (self.height is None):
            raise ValueError("Asset dimensions need both width and height")
        return self


class AssetRegistry(OWModel):
    format: Literal["owvn.assets"] = "owvn.assets"
    format_version: int = Field(default=1, ge=1, le=1)
    assets: list[Asset] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> AssetRegistry:
        ids = [asset.id for asset in self.assets]
        if len(ids) != len(set(ids)):
            raise ValueError("Asset ids must be unique")
        paths = [asset.path.lower() for asset in self.assets]
        if len(paths) != len(set(paths)):
            raise ValueError("Asset paths must be unique")
        return self

    def by_id(self, asset_id: str) -> Asset | None:
        return next((asset for asset in self.assets if asset.id == asset_id), None)

    def by_path(self, path: str) -> Asset | None:
        normalized = path.replace("\\", "/").removeprefix("assets/")
        return next((asset for asset in self.assets if asset.path == normalized), None)


class SpriteAttribute(OWModel):
    id: str = Field(pattern=ID_PATTERN)
    image: str = Field(pattern=ASSET_PATH_PATTERN)
    default: bool = False

    @field_validator("image")
    @classmethod
    def _image(cls, value: str) -> str:
        return validate_asset_path(value) or value


class SpriteLayer(OWModel):
    id: str = Field(pattern=ID_PATTERN)
    attributes: list[SpriteAttribute] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_attributes(self) -> SpriteLayer:
        ids = [attribute.id for attribute in self.attributes]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Sprite layer {self.id!r} has duplicate attribute ids")
        if sum(1 for attribute in self.attributes if attribute.default) > 1:
            raise ValueError(f"Sprite layer {self.id!r} has more than one default attribute")
        return self


class SpriteCue(OWModel):
    sprite: str = Field(pattern=ID_PATTERN)
    action: Literal["show", "hide"] = "show"
    attributes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _cue(self) -> SpriteCue:
        if self.action == "hide" and self.attributes:
            raise ValueError("A hide sprite cue cannot set attributes")
        if len(self.attributes) != len(set(self.attributes)):
            raise ValueError("Sprite cue attributes must be unique")
        return self


class Project(OWModel):
    format: Literal["owvn.project"] = "owvn.project"
    format_version: int = Field(default=2, ge=1, le=2)
    id: str = Field(pattern=ID_PATTERN)
    name: str = Field(min_length=1, max_length=200)
    engine: EngineTarget = Field(default_factory=EngineTarget)
    content_version: int = Field(default=1, ge=1)
    start_dialogue: str = Field(default="arrival", pattern=ID_PATTERN)
    start_scene: str | None = Field(default=None, pattern=ID_PATTERN)
    start_location: str | None = Field(default=None, pattern=ID_PATTERN)
    created_with: str = "0.1.0"
    settings: ProjectSettings
    extensions: dict[str, Any] = Field(default_factory=dict)


class ContentRecord(OWModel):
    id: str = Field(pattern=ID_PATTERN)
    schema_version: int = Field(default=2, ge=1, le=2)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=8000)
    tags: list[str] = Field(default_factory=list)
    extensions: dict[str, Any] = Field(default_factory=dict)

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for tag in value:
            normalized = tag.strip().lower()
            if not normalized:
                raise ValueError("Tags may not be empty")
            if not normalized.replace("-", "_").replace("_", "").isalnum():
                raise ValueError(f"Invalid tag: {tag!r}")
            if normalized not in cleaned:
                cleaned.append(normalized)
        return cleaned


class Sprite(ContentRecord):
    character: str = Field(pattern=ID_PATTERN)
    base: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    layers: list[SpriteLayer] = Field(default_factory=list)
    position: Literal["left", "center", "right"] = "center"
    zoom: float = Field(default=1.0, ge=0.1, le=3.0)

    @field_validator("base")
    @classmethod
    def _base(cls, value: str | None) -> str | None:
        return validate_asset_path(value)

    @model_validator(mode="after")
    def _sprite(self) -> Sprite:
        if not self.base and not self.layers:
            raise ValueError("A sprite needs a base image or at least one layer")
        layer_ids = [layer.id for layer in self.layers]
        if len(layer_ids) != len(set(layer_ids)):
            raise ValueError(f"Sprite {self.id!r} has duplicate layer ids")
        attribute_ids = [attribute.id for layer in self.layers for attribute in layer.attributes]
        if len(attribute_ids) != len(set(attribute_ids)):
            raise ValueError(f"Sprite {self.id!r} has duplicate attribute ids across layers")
        return self


class Character(ContentRecord):
    title: str | None = Field(default=None, max_length=120)
    dialogue_color: str = Field(default="#e8e8e8", pattern=HEX_COLOR_PATTERN)
    portrait: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    voice: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)

    @field_validator("portrait", "voice")
    @classmethod
    def _asset_paths(cls, value: str | None) -> str | None:
        return validate_asset_path(value)

    @field_validator("id")
    @classmethod
    def _reserved_ids(cls, value: str) -> str:
        if value in {"narrator", "system"}:
            raise ValueError(f"Character id {value!r} is reserved")
        return value


class Location(ContentRecord):
    region: str | None = Field(default=None, max_length=120)
    background: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    music: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    ambience: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    connections: list[str] = Field(default_factory=list)
    map_x: int | None = Field(default=None, ge=0, le=1000)
    map_y: int | None = Field(default=None, ge=0, le=1000)
    travel_minutes: int = Field(default=15, ge=0, le=1440)

    @field_validator("background", "music", "ambience")
    @classmethod
    def _asset_path(cls, value: str | None) -> str | None:
        return validate_asset_path(value)

    @field_validator("connections")
    @classmethod
    def _unique_connections(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("Location connections must be unique")
        return value

    @model_validator(mode="after")
    def _map_position(self) -> Location:
        if (self.map_x is None) != (self.map_y is None):
            raise ValueError("Location map coordinates need both mapX and mapY")
        return self


class Variable(ContentRecord):
    var_type: Literal["bool", "int", "float", "string"] = Field(default="int", alias="type")
    scope: Literal["player", "world"] = "player"
    initial: Any = 0
    minimum: int | float | None = None
    maximum: int | float | None = None
    options: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _coerce_float_initial(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        kind = data.get("var_type", data.get("type"))
        initial = data.get("initial")
        if kind == "float" and isinstance(initial, int) and not isinstance(initial, bool):
            data = dict(data)
            data["initial"] = float(initial)
        return data

    @model_validator(mode="after")
    def _type_and_bounds(self) -> Variable:
        value = self.initial
        if self.var_type == "bool":
            if not isinstance(value, bool):
                raise ValueError("Bool variable initial value must be true or false")
            if self.minimum is not None or self.maximum is not None:
                raise ValueError("Bool variables cannot have numeric bounds")
        elif self.var_type == "int":
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError("Int variable initial value must be an integer")
        elif self.var_type == "float":
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ValueError("Float variable initial value must be numeric")
        elif self.var_type == "string":
            if not isinstance(value, str):
                raise ValueError("String variable initial value must be text")
            if self.minimum is not None or self.maximum is not None:
                raise ValueError("String variables cannot have numeric bounds")
            if self.options and value not in self.options:
                raise ValueError("String variable initial value must be one of its options")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("Variable minimum cannot exceed maximum")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if self.minimum is not None and value < self.minimum:
                raise ValueError("Variable initial value is below its minimum")
            if self.maximum is not None and value > self.maximum:
                raise ValueError("Variable initial value is above its maximum")
        if self.options and self.var_type != "string":
            raise ValueError("Only string variables may declare options")
        return self


class Condition(OWModel):
    type: Literal["variable", "quest", "item", "relationship", "time", "money", "clue"]
    op: Literal["==", "!=", ">", ">=", "<", "<="] = "=="
    variable: str | None = Field(default=None, pattern=ID_PATTERN)
    quest: str | None = Field(default=None, pattern=ID_PATTERN)
    stage: str | None = Field(default=None, pattern=ID_PATTERN)
    item: str | None = Field(default=None, pattern=ID_PATTERN)
    clue: str | None = Field(default=None, pattern=ID_PATTERN)
    character: str | None = Field(default=None, pattern=ID_PATTERN)
    dimension: str | None = Field(default=None, pattern=ID_PATTERN)
    value: Any = None
    weekday: Weekday | None = None
    daypart: DayPart | None = None

    @model_validator(mode="after")
    def _shape(self) -> Condition:
        if self.type == "variable":
            if not self.variable:
                raise ValueError("A variable condition needs a variable")
            if self.value is None:
                raise ValueError("A variable condition needs a value")
        elif self.type == "quest":
            if not self.quest or not self.stage:
                raise ValueError("A quest condition needs a quest and a stage")
            if self.op not in {"==", "!="}:
                raise ValueError("Quest conditions only support == and !=")
        elif self.type == "item":
            if not self.item:
                raise ValueError("An item condition needs an item")
            if not isinstance(self.value, int) or isinstance(self.value, bool) or self.value < 0:
                raise ValueError("An item condition needs a non-negative quantity")
        elif self.type == "relationship":
            if not self.character or not self.dimension:
                raise ValueError("A relationship condition needs a character and a dimension")
            if not isinstance(self.value, (int, float)) or isinstance(self.value, bool):
                raise ValueError("A relationship condition needs a numeric value")
        elif self.type == "time":
            if not self.weekday and not self.daypart:
                raise ValueError("A time condition needs a weekday or a daypart")
        elif self.type == "money":
            if not isinstance(self.value, int) or isinstance(self.value, bool) or self.value < 0:
                raise ValueError("A money condition needs a non-negative amount")
        elif self.type == "clue":
            if not self.clue:
                raise ValueError("A clue condition needs a clue")
            if self.op not in {"==", "!="}:
                raise ValueError("Clue conditions only support == and !=")
        return self


class ConditionGroup(OWModel):
    """A recursive boolean expression over the supported condition leaves.

    all and any require at least one child; not requires exactly one. The root
    of every gated record is a group, so serialized conditions always have the
    same object shape. Flat v1 lists are normalized by ConditionField and by the
    registered record migration.
    """

    type: Literal["all", "any", "not"]
    children: list["ConditionExpression"] = Field(min_length=1)

    @model_validator(mode="after")
    def _shape(self) -> ConditionGroup:
        if self.type == "not" and len(self.children) != 1:
            raise ValueError("A not condition group needs exactly one child")
        if condition_node_count(self) > MAX_CONDITION_NODES:
            raise ValueError(f"A condition expression may contain at most {MAX_CONDITION_NODES} nodes")
        if condition_depth(self) > MAX_CONDITION_DEPTH:
            raise ValueError(f"A condition expression may be at most {MAX_CONDITION_DEPTH} levels deep")
        return self


ConditionExpression = Annotated[
    Union[Condition, ConditionGroup], Field(discriminator="type")
]


def condition_node_count(node: ConditionExpression) -> int:
    if isinstance(node, ConditionGroup):
        return 1 + sum(condition_node_count(child) for child in node.children)
    return 1


def condition_depth(node: ConditionExpression) -> int:
    if isinstance(node, ConditionGroup):
        return 1 + max(condition_depth(child) for child in node.children)
    return 1


def _coerce_condition_root(value: Any) -> Any:
    """Accept v1 flat lists and leaf roots while normalizing output to groups."""

    if value is None:
        return None
    if isinstance(value, ConditionGroup):
        return value
    if isinstance(value, Condition):
        return {"type": "all", "children": [value]}
    if isinstance(value, list):
        if not value:
            return None
        return {"type": "all", "children": value}
    if isinstance(value, dict):
        if value.get("type") in {"all", "any", "not"}:
            return value
        return {"type": "all", "children": [value]}
    return value


ConditionField = Annotated[
    ConditionGroup | None,
    BeforeValidator(_coerce_condition_root),
]


ConditionGroup.model_rebuild()


class Choice(OWModel):
    id: str | None = Field(default=None, pattern=ID_PATTERN)
    text: str = Field(min_length=1, max_length=500)
    target: str = Field(pattern=ID_PATTERN)
    tooltip: str | None = Field(default=None, max_length=500)
    line_id: str | None = Field(default=None, pattern=LINE_ID_PATTERN)
    conditions: ConditionField = None


class Effect(OWModel):
    type: Literal[
        "set_variable",
        "add_variable",
        "set_quest_stage",
        "give_item",
        "remove_item",
        "change_relationship",
        "advance_time",
        "change_money",
        "play_music",
        "stop_music",
        "play_sound",
        "discover_clue",
    ]
    variable: str | None = Field(default=None, pattern=ID_PATTERN)
    value: Any = None
    quest: str | None = Field(default=None, pattern=ID_PATTERN)
    stage: str | None = Field(default=None, pattern=ID_PATTERN)
    item: str | None = Field(default=None, pattern=ID_PATTERN)
    clue: str | None = Field(default=None, pattern=ID_PATTERN)
    quantity: int = Field(default=1, ge=1, le=999)
    character: str | None = Field(default=None, pattern=ID_PATTERN)
    dimension: str | None = Field(default=None, pattern=ID_PATTERN)
    minutes: int | None = Field(default=None, ge=1, le=10080)
    asset: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    fade_seconds: float | None = Field(default=None, ge=0.0, le=30.0)

    @field_validator("asset")
    @classmethod
    def _asset_path(cls, value: str | None) -> str | None:
        return validate_asset_path(value)

    @model_validator(mode="after")
    def _shape(self) -> Effect:
        if self.type in {"set_variable", "add_variable"}:
            if not self.variable:
                raise ValueError("A variable effect needs a variable")
            if self.value is None:
                raise ValueError("A variable effect needs a value")
        elif self.type == "set_quest_stage":
            if not self.quest or not self.stage:
                raise ValueError("A quest effect needs a quest and a stage")
        elif self.type in {"give_item", "remove_item"}:
            if not self.item:
                raise ValueError("An item effect needs an item")
        elif self.type == "change_relationship":
            if not self.character or not self.dimension:
                raise ValueError("A relationship effect needs a character and a dimension")
            if not isinstance(self.value, (int, float)) or isinstance(self.value, bool):
                raise ValueError("A relationship effect needs a numeric value")
        elif self.type == "advance_time":
            if self.minutes is None:
                raise ValueError("An advance_time effect needs minutes")
        elif self.type == "change_money":
            if not isinstance(self.value, int) or isinstance(self.value, bool):
                raise ValueError("A change_money effect needs an integer amount")
        elif self.type in {"play_music", "play_sound"}:
            if not self.asset:
                raise ValueError(f"A {self.type} effect needs an asset")
        elif self.type == "discover_clue":
            if not self.clue:
                raise ValueError("A discover_clue effect needs a clue")
        elif self.type == "stop_music":
            if self.asset:
                raise ValueError("A stop_music effect does not take an asset")
        return self


class QuestStage(OWModel):
    id: str = Field(pattern=ID_PATTERN)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    outcome: Literal["active", "complete", "failed"] = "active"


class Quest(ContentRecord):
    initial_stage: str = Field(pattern=ID_PATTERN)
    stages: list[QuestStage] = Field(min_length=1)

    @model_validator(mode="after")
    def _stages(self) -> Quest:
        ids = [stage.id for stage in self.stages]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Quest {self.id!r} has duplicate stage ids")
        if self.initial_stage not in ids:
            raise ValueError(f"Quest {self.id!r} initial stage does not exist")
        return self


class Item(ContentRecord):
    item_type: Literal["key", "consumable", "equipment", "material"] = "key"
    stackable: bool = True
    icon: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    value: int = Field(default=0, ge=0, le=1_000_000)
    initial_quantity: int = Field(default=0, ge=0, le=999)

    @model_validator(mode="after")
    def _initial_quantity(self) -> Item:
        if not self.stackable and self.initial_quantity > 1:
            raise ValueError("Non-stackable items can start with at most one")
        return self

    @field_validator("icon")
    @classmethod
    def _asset_path(cls, value: str | None) -> str | None:
        return validate_asset_path(value)


class Relationship(ContentRecord):
    character: str = Field(pattern=ID_PATTERN)
    dimension: str = Field(default="trust", pattern=ID_PATTERN)
    initial: int = Field(default=0, ge=-1000, le=1000)
    minimum: int = Field(default=-100, ge=-1000, le=1000)
    maximum: int = Field(default=100, ge=-1000, le=1000)

    @model_validator(mode="after")
    def _bounds(self) -> Relationship:
        if self.minimum > self.maximum:
            raise ValueError("Relationship minimum cannot exceed maximum")
        if not self.minimum <= self.initial <= self.maximum:
            raise ValueError("Relationship initial value is outside its bounds")
        return self


class SceneOutcome(OWModel):
    """A labeled exit from a scene step.

    Outcomes are evaluated in order after the step's dialogue. The first
    outcome whose conditions pass wins. target=None ends the scene.
    When no outcome passes, the scene falls through to the next step.
    """

    label: str = Field(default="", max_length=80)
    target: str | None = Field(default=None, pattern=ID_PATTERN)
    conditions: ConditionField = None


class SceneStep(OWModel):
    id: str = Field(pattern=ID_PATTERN)
    dialogue: str = Field(pattern=ID_PATTERN)
    note: str = Field(default="", max_length=500)
    transition: TransitionName | None = None
    conditions: ConditionField = None
    effects: list[Effect] = Field(default_factory=list)
    outcomes: list[SceneOutcome] = Field(default_factory=list)


def scene_step_edges(step: SceneStep, next_step: str | None) -> list[str | None]:
    """Return possible targets after a step, in evaluation order."""

    if not step.outcomes:
        return [next_step]
    edges: list[str | None] = []
    for outcome in step.outcomes:
        edges.append(outcome.target)
        if outcome.conditions is None:
            break
    else:
        edges.append(next_step)
    return edges


def scene_cycle(steps: list[SceneStep]) -> list[str] | None:
    """Return one cycle in the scene graph, or None when it is acyclic."""

    order = [step.id for step in steps]
    edges = {
        step.id: scene_step_edges(
            step, order[position + 1] if position + 1 < len(order) else None
        )
        for position, step in enumerate(steps)
    }
    visiting: set[str] = set()
    visited: set[str] = set()
    stack: list[str] = []

    def visit(step_id: str) -> list[str] | None:
        if step_id in visiting:
            start = stack.index(step_id)
            return stack[start:] + [step_id]
        if step_id in visited:
            return None
        visiting.add(step_id)
        stack.append(step_id)
        for target in edges[step_id]:
            if target is None:
                continue
            found = visit(target)
            if found is not None:
                return found
        stack.pop()
        visiting.remove(step_id)
        visited.add(step_id)
        return None

    if not order:
        return None
    return visit(order[0])


def unreachable_scene_steps(steps: list[SceneStep]) -> list[str]:
    """Return step ids that cannot be reached from the first step."""

    if not steps:
        return []
    order = [step.id for step in steps]
    edges = {
        step.id: scene_step_edges(
            step, order[position + 1] if position + 1 < len(order) else None
        )
        for position, step in enumerate(steps)
    }
    reached: set[str] = set()
    pending = [order[0]]
    while pending:
        step_id = pending.pop()
        if step_id in reached:
            continue
        reached.add(step_id)
        pending.extend(target for target in edges[step_id] if target is not None)
    return [step_id for step_id in order if step_id not in reached]


class Scene(ContentRecord):
    location: str | None = Field(default=None, pattern=ID_PATTERN)
    background: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    music: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    ambience: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    transition: TransitionName | None = None
    steps: list[SceneStep] = Field(min_length=1)

    @field_validator("background", "music", "ambience")
    @classmethod
    def _asset_path(cls, value: str | None) -> str | None:
        return validate_asset_path(value)

    @model_validator(mode="after")
    def _steps(self) -> Scene:
        ids = [step.id for step in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Scene {self.id!r} has duplicate step ids")
        known = set(ids)
        for step in self.steps:
            for outcome in step.outcomes:
                if outcome.target is not None and outcome.target not in known:
                    raise ValueError(
                        f"Scene {self.id!r} step {step.id!r} outcome targets "
                        f"unknown step {outcome.target!r}"
                    )
        cycle = scene_cycle(self.steps)
        if cycle is not None:
            raise ValueError(
                f"Scene {self.id!r} has a cycle: " + " -> ".join(cycle)
            )
        return self


class Ending(ContentRecord):
    priority: int = Field(default=0, ge=-1000, le=1000)
    hidden: bool = False
    epilogue: str = Field(default="", max_length=12000)
    conditions: ConditionField = None
    effects: list[Effect] = Field(default_factory=list)


class Schedule(ContentRecord):
    character: str = Field(pattern=ID_PATTERN)
    location: str = Field(pattern=ID_PATTERN)
    weekdays: list[Weekday] = Field(default_factory=list)
    start_minute: int = Field(default=480, ge=0, le=1439)
    end_minute: int = Field(default=1080, ge=0, le=1439)
    activity: str = Field(default="", max_length=300)
    priority: int = Field(default=0, ge=-1000, le=1000)
    conditions: ConditionField = None

    @field_validator("weekdays")
    @classmethod
    def _unique_weekdays(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("Schedule weekdays must be unique")
        return value

    @model_validator(mode="after")
    def _window(self) -> Schedule:
        if self.start_minute == self.end_minute:
            raise ValueError("Schedule start and end minutes must differ")
        return self


class ActionVariableCost(OWModel):
    variable: str = Field(pattern=ID_PATTERN)
    amount: int | float = 1

    @field_validator("amount", mode="before")
    @classmethod
    def _not_boolean(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("A variable cost needs a number, not a boolean")
        return value

    @model_validator(mode="after")
    def _positive(self) -> ActionVariableCost:
        if self.amount <= 0:
            raise ValueError("A variable cost needs a positive amount")
        return self


class ActionItemCost(OWModel):
    item: str = Field(pattern=ID_PATTERN)
    quantity: int = Field(default=1, ge=1, le=999)


class ActionCost(OWModel):
    """Declarative, preflighted costs for an action."""

    minutes: int = Field(default=0, ge=0, le=10080)
    money: int = Field(default=0, ge=0, le=1_000_000_000)
    variables: list[ActionVariableCost] = Field(default_factory=list, max_length=16)
    items: list[ActionItemCost] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def _unique_costs(self) -> ActionCost:
        variables = [cost.variable for cost in self.variables]
        items = [cost.item for cost in self.items]
        if len(variables) != len(set(variables)):
            raise ValueError("Action variable costs must be unique")
        if len(items) != len(set(items)):
            raise ValueError("Action item costs must be unique")
        return self

    def is_free(self) -> bool:
        return not (
            self.minutes
            or self.money
            or self.variables
            or self.items
        )


class Action(ContentRecord):
    """A player-invoked verb shown by the generated action hub."""

    locations: list[str] = Field(default_factory=list, max_length=64)
    category: str = Field(default="General", min_length=1, max_length=80)
    order: int = Field(default=0, ge=-1000, le=1000)
    hidden: bool = False
    conditions: ConditionField = None
    effects: list[Effect] = Field(default_factory=list)
    cost: ActionCost = Field(default_factory=ActionCost)
    result_text: str = Field(default="", max_length=8000)
    locked_text: str = Field(default="Not available right now.", max_length=500)
    dialogue: str | None = Field(default=None, pattern=ID_PATTERN)
    once: bool = False
    once_per_day: bool = False
    cooldown_minutes: int = Field(default=0, ge=0, le=10080)

    @field_validator("locations")
    @classmethod
    def _unique_locations(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("Action locations must be unique")
        for location in value:
            if not re.fullmatch(ID_PATTERN, location):
                raise ValueError(f"Invalid location id {location!r}")
        return value

    @model_validator(mode="after")
    def _usage_policy(self) -> Action:
        if self.once and self.once_per_day:
            raise ValueError("An action cannot be both once and once_per_day")
        return self


class Clue(ContentRecord):
    """A discoverable evidence record tracked in saved state."""

    category: str = Field(default="Evidence", min_length=1, max_length=80)
    order: int = Field(default=0, ge=-1000, le=1000)
    hidden: bool = False
    initial: bool = False


class Encounter(ContentRecord):
    location: str = Field(pattern=ID_PATTERN)
    character: str | None = Field(default=None, pattern=ID_PATTERN)
    dialogue: str = Field(pattern=ID_PATTERN)
    priority: int = Field(default=0, ge=-1000, le=1000)
    once: bool = True
    cooldown_minutes: int = Field(default=0, ge=0, le=10080)
    conditions: ConditionField = None
    effects: list[Effect] = Field(default_factory=list)


class Event(ContentRecord):
    trigger: Literal["start", "dialogue_end", "travel"] = "start"
    priority: int = Field(default=0, ge=-1000, le=1000)
    once: bool = True
    conditions: ConditionField = None
    effects: list[Effect] = Field(default_factory=list)

    @model_validator(mode="after")
    def _has_effect(self) -> Event:
        if not self.effects:
            raise ValueError(f"Event {self.id!r} needs at least one effect")
        return self


class DialogueNode(OWModel):
    id: str = Field(pattern=ID_PATTERN)
    type: Literal["say", "choice", "jump", "effect", "end"]
    speaker: str | None = Field(default=None, pattern=ID_PATTERN)
    text: str | None = Field(default=None, max_length=8000)
    line_id: str | None = Field(default=None, pattern=LINE_ID_PATTERN)
    next: str | None = Field(default=None, pattern=ID_PATTERN)
    target: str | None = Field(default=None, pattern=ID_PATTERN)
    sprite: SpriteCue | None = None
    sound: str | None = Field(default=None, pattern=ASSET_PATH_PATTERN)
    choices: list[Choice] = Field(default_factory=list)
    effects: list[Effect] = Field(default_factory=list)

    @field_validator("sound")
    @classmethod
    def _sound_path(cls, value: str | None) -> str | None:
        return validate_asset_path(value)

    @model_validator(mode="after")
    def _shape(self) -> DialogueNode:
        if self.type == "say":
            if not self.text:
                raise ValueError(f"Say node {self.id!r} needs text")
            if self.target or self.choices:
                raise ValueError(f"Say node {self.id!r} uses next, not target/choices")
            if self.sprite and self.sprite.action == "show" and not self.sprite.attributes:
                pass
        if self.type != "say" and (self.sprite or self.sound):
            raise ValueError(f"Node {self.id!r} can only set sprite and sound cues when it is a say node")
        elif self.type == "choice":
            if self.line_id:
                raise ValueError(f"Choice node {self.id!r} localizes each choice, not the node")
            if not self.choices:
                raise ValueError(f"Choice node {self.id!r} needs at least one choice")
            if self.text or self.target or self.next:
                raise ValueError(f"Choice node {self.id!r} only uses choices and effects")
        elif self.type == "jump":
            if not self.target:
                raise ValueError(f"Jump node {self.id!r} needs a target")
            if self.text or self.next or self.choices or self.effects or self.line_id:
                raise ValueError(f"Jump node {self.id!r} only uses target")
        elif self.type == "effect":
            if not self.effects:
                raise ValueError(f"Effect node {self.id!r} needs at least one effect")
            if self.text or self.target or self.choices or self.line_id:
                raise ValueError(f"Effect node {self.id!r} only uses effects and next")
        elif self.type == "end":
            if self.text or self.target or self.next or self.choices or self.effects or self.line_id:
                raise ValueError(f"End node {self.id!r} cannot have text, targets, choices, or effects")
        return self


class Dialogue(ContentRecord):
    entry: str = Field(pattern=ID_PATTERN)
    nodes: list[DialogueNode] = Field(min_length=1)

    def line_id_for(self, node: DialogueNode, choice_index: int | None = None) -> str:
        """Return the explicit or deterministic localization key for a line."""

        if node.type == "say":
            return node.line_id or f"line_{self.id}_{node.id}"
        if node.type == "choice" and choice_index is not None:
            choice = node.choices[choice_index]
            # Choice IDs are stable; choice order is not. Deriving from the ID keeps
            # localization keys valid when choices are reordered in the studio.
            suffix = choice.id or f"{node.id}_c{choice_index + 1}"
            return choice.line_id or f"line_{self.id}_{suffix}"
        raise ValueError(f"Node {node.id!r} has no localizable line")

    @model_validator(mode="after")
    def _graph(self) -> Dialogue:
        node_ids = [node.id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError(f"Dialogue {self.id!r} has duplicate node ids")
        known = set(node_ids)
        if self.entry not in known:
            raise ValueError(f"Dialogue {self.id!r} entry {self.entry!r} does not exist")
        choice_ids: list[str] = []
        line_ids: list[str] = []
        for node in self.nodes:
            targets: list[str] = []
            if node.next:
                targets.append(node.next)
            if node.target:
                targets.append(node.target)
            targets.extend(choice.target for choice in node.choices)
            for target in targets:
                if target not in known:
                    raise ValueError(f"Dialogue {self.id!r} references missing node {target!r}")
            if node.type == "say":
                line_ids.append(self.line_id_for(node))
            for index, choice in enumerate(node.choices, start=1):
                choice_ids.append(choice.id or f"{node.id}_{index}")
                line_ids.append(self.line_id_for(node, index - 1))
        if len(choice_ids) != len(set(choice_ids)):
            raise ValueError(f"Dialogue {self.id!r} has duplicate choice ids")
        if len(line_ids) != len(set(line_ids)):
            raise ValueError(f"Dialogue {self.id!r} has duplicate localization line ids")
        return self


class TranslationLine(OWModel):
    model_config = ConfigDict(str_strip_whitespace=False)

    line_id: str = Field(pattern=LINE_ID_PATTERN)
    source: str = Field(default="", max_length=8000)
    translation: str = Field(default="", max_length=8000)


class TranslationCatalog(OWModel):
    format: Literal["owvn.localization"] = "owvn.localization"
    format_version: int = 1
    language: str = Field(pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    lines: list[TranslationLine] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_lines(self) -> TranslationCatalog:
        ids = [line.line_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Translation catalog has duplicate line ids")
        return self


class ContentPack(OWModel):
    format: Literal["owvn.content-pack"] = "owvn.content-pack"
    format_version: int = 1
    project_id: str
    project_name: str
    content_version: int
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    engine: EngineTarget
    settings: ProjectSettings
    theme: Theme = Field(default_factory=Theme)
    assets: AssetRegistry = Field(default_factory=AssetRegistry)
    start_location: str | None = None
    counts: dict[str, int]
    characters: list[Character]
    locations: list[Location]
    variables: list[Variable]
    dialogues: list[Dialogue]
    events: list[Event]
    quests: list[Quest]
    items: list[Item]
    relationships: list[Relationship]
    scenes: list[Scene]
    endings: list[Ending]
    schedules: list[Schedule]
    encounters: list[Encounter]
    actions: list[Action] = Field(default_factory=list)
    clues: list[Clue] = Field(default_factory=list)
    sprites: list[Sprite] = Field(default_factory=list)
    translations: dict[str, TranslationCatalog] = Field(default_factory=dict)


for _model in (DayCycle, ProjectSettings, ContentPack):
    _model.model_rebuild()


def dump(model: BaseModel, *, exclude_none: bool = True) -> dict[str, Any]:
    return model.model_dump(by_alias=True, mode="json", exclude_none=exclude_none)
