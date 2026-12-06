from __future__ import annotations

from dataclasses import dataclass, field

from .models import (
    Action,
    Character,
    Clue,
    Dialogue,
    Encounter,
    Ending,
    Event,
    Item,
    Location,
    Quest,
    Relationship,
    Scene,
    Schedule,
    Sprite,
    TranslationCatalog,
    Variable,
)


@dataclass(slots=True)
class ContentBundle:
    characters: list[Character] = field(default_factory=list)
    locations: list[Location] = field(default_factory=list)
    variables: list[Variable] = field(default_factory=list)
    dialogues: list[Dialogue] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    quests: list[Quest] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)
    relationships: list[Relationship] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    endings: list[Ending] = field(default_factory=list)
    schedules: list[Schedule] = field(default_factory=list)
    encounters: list[Encounter] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    clues: list[Clue] = field(default_factory=list)
    sprites: list[Sprite] = field(default_factory=list)
    translations: dict[str, TranslationCatalog] = field(default_factory=dict)

    def character(self, record_id: str) -> Character | None:
        return next((item for item in self.characters if item.id == record_id), None)

    def location(self, record_id: str) -> Location | None:
        return next((item for item in self.locations if item.id == record_id), None)

    def variable(self, record_id: str) -> Variable | None:
        return next((item for item in self.variables if item.id == record_id), None)

    def dialogue(self, record_id: str) -> Dialogue | None:
        return next((item for item in self.dialogues if item.id == record_id), None)

    def event(self, record_id: str) -> Event | None:
        return next((item for item in self.events if item.id == record_id), None)

    def quest(self, record_id: str) -> Quest | None:
        return next((item for item in self.quests if item.id == record_id), None)

    def item(self, record_id: str) -> Item | None:
        return next((item for item in self.items if item.id == record_id), None)

    def relationship(self, record_id: str) -> Relationship | None:
        return next((item for item in self.relationships if item.id == record_id), None)

    def scene(self, record_id: str) -> Scene | None:
        return next((item for item in self.scenes if item.id == record_id), None)

    def ending(self, record_id: str) -> Ending | None:
        return next((item for item in self.endings if item.id == record_id), None)

    def schedule(self, record_id: str) -> Schedule | None:
        return next((item for item in self.schedules if item.id == record_id), None)

    def encounter(self, record_id: str) -> Encounter | None:
        return next((item for item in self.encounters if item.id == record_id), None)

    def action(self, record_id: str) -> Action | None:
        return next((item for item in self.actions if item.id == record_id), None)

    def clue(self, record_id: str) -> Clue | None:
        return next((item for item in self.clues if item.id == record_id), None)

    def sprite(self, record_id: str) -> Sprite | None:
        return next((item for item in self.sprites if item.id == record_id), None)

    def translation(self, language: str) -> TranslationCatalog | None:
        return self.translations.get(language)

    def relationship_for(self, character: str, dimension: str) -> Relationship | None:
        return next(
            (
                item
                for item in self.relationships
                if item.character == character and item.dimension == dimension
            ),
            None,
        )

    def counts(self) -> dict[str, int]:
        return {
            "characters": len(self.characters),
            "locations": len(self.locations),
            "variables": len(self.variables),
            "dialogues": len(self.dialogues),
            "events": len(self.events),
            "quests": len(self.quests),
            "items": len(self.items),
            "relationships": len(self.relationships),
            "scenes": len(self.scenes),
            "endings": len(self.endings),
            "schedules": len(self.schedules),
            "encounters": len(self.encounters),
            "actions": len(self.actions),
            "clues": len(self.clues),
            "sprites": len(self.sprites),
        }
