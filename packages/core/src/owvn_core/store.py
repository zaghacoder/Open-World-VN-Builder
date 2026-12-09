from __future__ import annotations

import copy
import ctypes
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, TypeVar

from pydantic import ValidationError as PydanticValidationError

from . import __version__
from .assets import import_asset as import_asset_file
from .assets import remove_asset as remove_asset_file
from .bundle import ContentBundle
from .errors import Issue, ProjectError, ValidationFailure
from .ids import new_project_id, slugify
from .migrations import (
    project_migrations,
    record_migrations,
)
from .models import (
    Action,
    ActionCost,
    Asset,
    AssetRegistry,
    Character,
    Clue,
    Choice,
    ClockSettings,
    Condition,
    DayCycle,
    Dialogue,
    DialogueNode,
    Effect,
    Encounter,
    Ending,
    EngineTarget,
    Event,
    Item,
    Location,
    Project,
    ProjectSettings,
    Quest,
    QuestStage,
    Relationship,
    Resolution,
    Scene,
    SceneStep,
    Schedule,
    Sprite,
    Theme,
    TranslationCatalog,
    Variable,
    dump,
)
from .validation import asset_references, issues_from_pydantic, raise_for_errors, validate_bundle


Record = (
    Character
    | Location
    | Variable
    | Dialogue
    | Scene
    | Event
    | Ending
    | Schedule
    | Encounter
    | Action
    | Clue
    | Quest
    | Item
    | Relationship
    | Sprite
)
RecordType = TypeVar(
    "RecordType",
    Character,
    Location,
    Variable,
    Dialogue,
    Scene,
    Event,
    Ending,
    Schedule,
    Encounter,
    Action,
    Clue,
    Quest,
    Item,
    Relationship,
    Sprite,
)

CONTENT_KINDS: dict[str, type[Record]] = {
    "characters": Character,
    "locations": Location,
    "variables": Variable,
    "dialogues": Dialogue,
    "scenes": Scene,
    "events": Event,
    "endings": Ending,
    "schedules": Schedule,
    "encounters": Encounter,
    "actions": Action,
    "clues": Clue,
    "quests": Quest,
    "items": Item,
    "relationships": Relationship,
    "sprites": Sprite,
}

# Earlier projects predate these collections. Their absence is not corruption;
# opening one creates empty folders so newer workspaces are usable.
LEGACY_EMPTY_KINDS = {
    "scenes",
    "endings",
    "schedules",
    "encounters",
    "sprites",
    "actions",
    "clues",
}

# Hand-authored scripts and notes. Only these file types cross the Advanced
# Mode editing boundary; generated build files remain read-only.
CUSTOM_SUFFIXES = frozenset({".rpy", ".py", ".json", ".md", ".txt"})


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    temp_path = Path(temporary)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, _json_text(value))


def read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise ProjectError(f"Missing file: {path}") from exc
    except UnicodeDecodeError as exc:
        raise ProjectError(f"File is not valid UTF-8: {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ProjectError(f"Invalid JSON in {path}: {exc}") from exc


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        process_query_limited_information = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(
            process_query_limited_information, False, pid
        )
        if not handle:
            return False
        try:
            return True
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _starter_bundle() -> ContentBundle:
    mara = Character(
        id="mara",
        name="Mara",
        title="Harbor keeper",
        description="The keeper of the lantern at the end of the pier.",
        tags=["starter", "cast"],
        dialogue_color="#f0c987",
    )
    harbor = Location(
        id="harbor",
        name="Old Harbor",
        description="A quiet harbor where the fog gathers after sunset.",
        tags=["starter"],
        region="North Reach",
        connections=["lighthouse"],
        map_x=180,
        map_y=520,
        travel_minutes=20,
    )
    lighthouse = Location(
        id="lighthouse",
        name="Lantern Point",
        description="A weathered lighthouse above the harbor.",
        tags=["starter"],
        region="North Reach",
        connections=["harbor"],
        map_x=620,
        map_y=220,
        travel_minutes=20,
    )
    visits = Variable(
        id="harbor_visits",
        name="Harbor Visits",
        description="How many times the player has chosen to stay.",
        tags=["starter", "state"],
        var_type="int",
        scope="player",
        initial=0,
        minimum=0,
        maximum=999,
    )
    lantern = Item(
        id="lantern",
        name="Storm Lantern",
        description="A brass lantern that still burns after the fog rolls in.",
        tags=["starter", "inventory"],
        item_type="key",
        stackable=False,
        value=5,
    )
    quest = Quest(
        id="find_keeper",
        name="Find the Keeper",
        description="Mara keeps the lantern at the end of the pier.",
        tags=["starter", "quest"],
        initial_stage="search",
        stages=[
            QuestStage(
                id="search",
                name="Search the pier",
                description="Look for the keeper beyond the fog.",
            ),
            QuestStage(
                id="return",
                name="Stay with Mara",
                description="The keeper has asked you to stay.",
                outcome="complete",
            ),
        ],
    )
    trust = Relationship(
        id="mara_trust",
        name="Mara - Trust",
        description="How much Mara trusts the player.",
        tags=["starter", "relationship"],
        character="mara",
        dimension="trust",
        initial=0,
        minimum=-10,
        maximum=10,
    )
    welcome = Event(
        id="lantern_welcome",
        name="The Lantern at the Pier",
        description="The first arrival gives the player a lantern and starts the quest.",
        tags=["starter", "event"],
        trigger="start",
        priority=10,
        once=True,
        conditions=[
            Condition(
                type="variable",
                variable="harbor_visits",
                op="==",
                value=0,
            )
        ],
        effects=[
            Effect(type="give_item", item="lantern"),
            Effect(type="set_quest_stage", quest="find_keeper", stage="search"),
            Effect(type="change_relationship", character="mara", dimension="trust", value=1),
        ],
    )
    dialogue = Dialogue(
        id="arrival",
        name="Arrival",
        description="The starter scene: a choice at the edge of the harbor.",
        tags=["starter"],
        entry="n1",
        nodes=[
            DialogueNode(
                id="n1",
                type="say",
                speaker="mara",
                text="The harbor is quiet tonight.",
                next="n2",
            ),
            DialogueNode(
                id="n2",
                type="say",
                text="A lantern burns at the end of the pier.",
                next="n3",
            ),
            DialogueNode(
                id="n3",
                type="say",
                speaker="mara",
                text="Stay a while? The fog is coming in.",
                next="n4",
            ),
            DialogueNode(
                id="n4",
                type="choice",
                choices=[
                    Choice(id="choice_stay", text="Stay a while", target="n5"),
                    Choice(id="choice_leave", text="Head home", target="n7"),
                ],
            ),
            DialogueNode(
                id="n5",
                type="effect",
                effects=[
                    Effect(type="set_variable", variable="harbor_visits", value=1),
                    Effect(type="set_quest_stage", quest="find_keeper", stage="return"),
                    Effect(
                        type="change_relationship",
                        character="mara",
                        dimension="trust",
                        value=1,
                    ),
                ],
                next="n6",
            ),
            DialogueNode(
                id="n6",
                type="say",
                speaker="mara",
                text="Then stay. The tide can wait.",
                next="n9",
            ),
            DialogueNode(
                id="n7",
                type="effect",
                effects=[Effect(type="set_variable", variable="harbor_visits", value=0)],
                next="n8",
            ),
            DialogueNode(
                id="n8",
                type="say",
                speaker="mara",
                text="Goodnight. Mind the fog.",
                next="n9",
            ),
            DialogueNode(id="n9", type="end"),
        ],
    )
    morning = Dialogue(
        id="morning",
        name="Morning After",
        description="A short coda shown only when the player chose to stay.",
        tags=["starter"],
        entry="m1",
        nodes=[
            DialogueNode(
                id="m1",
                type="say",
                text="By morning, the lantern has burned low.",
                next="m2",
            ),
            DialogueNode(
                id="m2",
                type="say",
                speaker="mara",
                text="You stayed. The harbor remembers that.",
                next="m3",
            ),
            DialogueNode(id="m3", type="end"),
        ],
    )
    greeting = Dialogue(
        id="harbor_greeting",
        name="Back at the Harbor",
        description="A small encounter when the player returns to the harbor.",
        tags=["starter", "encounter"],
        entry="g1",
        nodes=[
            DialogueNode(
                id="g1",
                type="say",
                speaker="mara",
                text="Back already? The fog missed you.",
                next="g2",
            ),
            DialogueNode(id="g2", type="end"),
        ],
    )
    night = Scene(
        id="harbor_night",
        name="A Night at the Harbor",
        description="The starter timeline: arrival, then a coda for those who stay.",
        tags=["starter"],
        location="harbor",
        steps=[
            SceneStep(id="arrival", dialogue="arrival", note="Meet Mara at the pier."),
            SceneStep(
                id="morning",
                dialogue="morning",
                note="Only after choosing to stay.",
                conditions=[
                    Condition(type="quest", quest="find_keeper", stage="return", op="==")
                ],
            ),
        ],
    )
    ending = Ending(
        id="stay_at_harbor",
        name="Stay at the Harbor",
        description="The keeper asks you to stay, and the fog finally lifts.",
        tags=["starter", "ending"],
        priority=10,
        epilogue="The lantern gutters, but the harbor is warm. Mara keeps the light.",
        conditions=[Condition(type="quest", quest="find_keeper", stage="return", op="==")],
    )
    schedule = Schedule(
        id="mara_harbor_day",
        name="Mara keeps the harbor",
        description="Mara is at the harbor during the day and early evening.",
        tags=["starter", "schedule"],
        character="mara",
        location="harbor",
        weekdays=[],
        start_minute=480,
        end_minute=1200,
        activity="Keeping the lantern and watching the pier.",
    )
    encounter = Encounter(
        id="mara_on_the_pier",
        name="Mara on the Pier",
        description="A one-time greeting when the player returns to the harbor.",
        tags=["starter", "encounter"],
        location="harbor",
        character="mara",
        dialogue="harbor_greeting",
        priority=5,
        once=True,
    )
    clue = Clue(
        id="harbor_ledger",
        name="The Harbor Ledger",
        description="Mara's notes on every ship that left the harbor after dark.",
        tags=["starter", "clue"],
        category="Evidence",
        initial=False,
    )
    action = Action(
        id="walk_the_pier",
        name="Walk the Pier",
        description="Take a slow turn along the water and listen to the fog.",
        tags=["starter", "action"],
        locations=["harbor"],
        category="Explore",
        order=10,
        cost=ActionCost(minutes=30),
        once_per_day=True,
        effects=[
            Effect(type="change_relationship", character="mara", dimension="trust", value=1),
            Effect(type="discover_clue", clue="harbor_ledger"),
        ],
        result_text="The fog thins for a moment. Mara's ledger is open on the rail.",
    )
    return ContentBundle(
        characters=[mara],
        locations=[harbor, lighthouse],
        variables=[visits],
        dialogues=[dialogue, morning, greeting],
        scenes=[night],
        events=[welcome],
        endings=[ending],
        schedules=[schedule],
        encounters=[encounter],
        actions=[action],
        clues=[clue],
        quests=[quest],
        items=[lantern],
        relationships=[trust],
    )


class ProjectStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        self.project: Project | None = None
        self.bundle = ContentBundle()
        self.theme = Theme()
        self.assets = AssetRegistry()
        self.translations: dict[str, TranslationCatalog] = {}
        self.issues: list[Issue] = []

    @classmethod
    def create(cls, root: Path | str, *, name: str) -> ProjectStore:
        name = name.strip()
        if not name:
            raise ProjectError("Project name may not be empty")
        target = Path(root).resolve()
        if target.exists() and not target.is_dir():
            raise ProjectError(f"Refusing to initialize over a file: {target}")
        if target.exists() and any(target.iterdir()):
            raise ProjectError(f"Refusing to initialize a non-empty directory: {target}")
        target.mkdir(parents=True, exist_ok=True)
        store = cls(target)
        bundle = _starter_bundle()
        project_id = new_project_id(name)
        save_prefix = slugify(project_id.replace("prj_", "", 1), fallback="world")
        project = Project(
            id=project_id,
            name=name,
            engine=EngineTarget(),
            content_version=1,
            start_dialogue="arrival",
            start_scene="harbor_night",
            start_location="harbor",
            created_with=__version__,
            settings=ProjectSettings(
                resolution=Resolution(),
                default_language="en",
                save_directory=f"owvn_{save_prefix}",
                developer=True,
                starting_money=12,
                clock=ClockSettings(start_day=1, start_weekday="monday", start_minute=480),
                day_cycle=DayCycle(enabled=True, wake_minute=420),
            ),
        )
        issues = validate_bundle(project, bundle)
        raise_for_errors(issues)
        for directory in CONTENT_KINDS:
            (target / "content" / directory).mkdir(parents=True, exist_ok=True)
        for directory in ("assets", "custom", ".owvn/tmp", ".owvn/backups"):
            (target / directory).mkdir(parents=True, exist_ok=True)
        atomic_write_json(target / "project.json", dump(project))
        atomic_write_json(target / "theme.json", dump(store.theme))
        atomic_write_json(target / "assets" / "registry.json", dump(store.assets))
        for kind, records in (
            ("characters", bundle.characters),
            ("locations", bundle.locations),
            ("variables", bundle.variables),
            ("dialogues", bundle.dialogues),
            ("scenes", bundle.scenes),
            ("events", bundle.events),
            ("endings", bundle.endings),
            ("schedules", bundle.schedules),
            ("encounters", bundle.encounters),
            ("actions", bundle.actions),
            ("clues", bundle.clues),
            ("quests", bundle.quests),
            ("items", bundle.items),
            ("relationships", bundle.relationships),
            ("sprites", bundle.sprites),
        ):
            for record in records:
                atomic_write_json(target / "content" / kind / f"{record.id}.json", dump(record))
        atomic_write_text(
            target / "custom" / "README.md",
            "# Custom scripts\n\nPut hand-written Ren'Py files here. They are copied into the build after generated files.\n",
        )
        store.project = project
        store.bundle = bundle
        store.issues = [issue for issue in issues if issue.severity == "warning"]
        return store

    @classmethod
    def open(cls, root: Path | str) -> ProjectStore:
        store = cls(root)
        store.load()
        return store

    @property
    def project_file(self) -> Path:
        return self.root / "project.json"

    def _backup(self, path: Path, reason: str) -> Path | None:
        if not path.exists():
            return None
        relative = path.relative_to(self.root)
        destination = (
            self.root
            / ".owvn"
            / "backups"
            / f"{_utc_stamp()}-{reason}-{uuid.uuid4().hex[:6]}"
            / relative
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
        return destination

    def _backup_paths(self, paths: list[Path], reason: str) -> Path | None:
        """Copy one coherent set of authored files into a single backup folder."""

        existing = [path for path in paths if path.is_file()]
        if not existing:
            return None
        folder = (
            self.root
            / ".owvn"
            / "backups"
            / f"{_utc_stamp()}-{reason}-{uuid.uuid4().hex[:6]}"
        )
        for source in existing:
            try:
                relative = source.resolve().relative_to(self.root.resolve())
            except ValueError as exc:
                raise ProjectError("Backup path is outside the project") from exc
            destination = folder / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return folder

    def backup_custom_file(self, path: Path, *, reason: str = "custom-write") -> Path | None:
        """Copy one existing custom file into the shared recovery store.

        The caller must already have resolved and contained *path*. This method
        re-checks ownership so future callers cannot turn it into a generic
        project-file backup primitive.
        """

        root = self.root.resolve()
        target = path.resolve()
        try:
            parts = target.relative_to(root).parts
        except ValueError as exc:
            raise ProjectError("Custom file is outside the project") from exc
        if not parts or parts[0] != "custom" or target.suffix.lower() not in CUSTOM_SUFFIXES:
            raise ProjectError("Only custom source files can be backed up")
        if not target.is_file():
            return None
        return self._backup(target, reason)

    def backup_custom_files(self, paths: list[Path], *, reason: str) -> Path | None:
        """Copy one coherent batch of custom files into a single backup folder.

        Ownership is re-checked for every path so a caller cannot use this to
        back up generated or structured files.
        """

        root = self.root.resolve()
        checked: list[Path] = []
        for path in paths:
            target = path.resolve()
            try:
                parts = target.relative_to(root).parts
            except ValueError as exc:
                raise ProjectError("Custom file is outside the project") from exc
            if not parts or parts[0] != "custom" or target.suffix.lower() not in CUSTOM_SUFFIXES:
                raise ProjectError("Only custom source files can be backed up")
            checked.append(target)
        return self._backup_paths(checked, reason)

    def backup_authored_file(self, path: Path, *, reason: str) -> Path | None:
        """Copy one authored scenario file into the shared recovery store.

        Scenarios are structured authoring content but live under scenarios/
        rather than custom/, so the custom-file guard cannot be reused. The
        caller must already have resolved *path*; this method re-checks that it
        is a plain JSON file inside the project's scenarios folder.
        """

        target = path.resolve()
        try:
            parts = target.relative_to(self.root.resolve()).parts
        except ValueError as exc:
            raise ProjectError("Scenario file is outside the project") from exc
        if len(parts) != 2 or parts[0] != "scenarios" or target.suffix.lower() != ".json":
            raise ProjectError("Only scenario files can be backed up this way")
        if not target.is_file():
            return None
        return self._backup(target, reason)

    def list_backups(self) -> list[dict[str, Any]]:
        """List recoverable file backups, newest first."""

        directory = self.root / ".owvn" / "backups"
        if not directory.is_dir():
            return []
        pattern = re.compile(
            r"^(?P<stamp>\d{8}T\d{6}\d{6}Z)-(?P<reason>.+)-(?P<token>[0-9a-f]{6})$"
        )
        entries: list[dict[str, Any]] = []
        for folder in directory.iterdir():
            if not folder.is_dir():
                continue
            match = pattern.match(folder.name)
            if not match:
                continue
            files = [item for item in folder.rglob("*") if item.is_file()]
            try:
                created = datetime.strptime(match.group("stamp"), "%Y%m%dT%H%M%S%fZ")
            except ValueError:
                created = datetime.fromtimestamp(folder.stat().st_mtime, timezone.utc)
            entries.append(
                {
                    "name": folder.name,
                    "reason": match.group("reason"),
                    "created": created.replace(tzinfo=timezone.utc).isoformat(),
                    "files": sorted(item.relative_to(folder).as_posix() for item in files),
                    "size": sum(item.stat().st_size for item in files),
                }
            )
        entries.sort(key=lambda entry: entry["created"], reverse=True)
        return entries

    def _restore_file(self, source: Path, relative: Path) -> None:
        destination = (self.root / relative).resolve()
        root = self.root.resolve()
        if destination != root and root not in destination.parents:
            raise ProjectError(f"Backup path escapes the project: {relative}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

    def _restore_snapshot(self, snapshot: Path) -> None:
        for relative in ("project.json", "theme.json"):
            source = snapshot / relative
            if source.is_file():
                self._restore_file(source, Path(relative))
        content = snapshot / "content"
        if content.is_dir():
            for source in content.rglob("*.json"):
                self._restore_file(source, source.relative_to(snapshot))
        custom = snapshot / "custom"
        if custom.is_dir():
            for source in custom.rglob("*"):
                if source.is_file():
                    self._restore_file(source, source.relative_to(snapshot))
        localization = snapshot / "localization"
        if localization.is_dir():
            for source in localization.rglob("*.json"):
                if source.is_file():
                    self._restore_file(source, source.relative_to(snapshot))
        registry = snapshot / "assets-registry.json"
        if registry.is_file():
            self._restore_file(registry, Path("assets") / "registry.json")

    def _backup_sources(self, name: str) -> dict[str, Path]:
        """Resolve a backup name to its restorable files without writing."""

        if not name or Path(name).name != name or "/" in name or "\\" in name:
            raise ProjectError("Invalid backup name")
        folder = (self.root / ".owvn" / "backups" / name).resolve()
        backups_root = (self.root / ".owvn" / "backups").resolve()
        if folder.parent != backups_root or not folder.is_dir():
            raise ProjectError(f"Unknown backup: {name}")

        available: dict[str, Path] = {}
        for source in folder.rglob("*"):
            if not source.is_file():
                continue
            relative = source.relative_to(folder)
            parts = relative.parts
            allowed = (
                relative.as_posix() in {"project.json", "theme.json", "assets/registry.json"}
                or (
                    len(parts) == 3
                    and parts[0] == "content"
                    and parts[1] in CONTENT_KINDS
                    and parts[2].endswith(".json")
                )
                or (
                    len(parts) == 2
                    and parts[0] == "localization"
                    and re.fullmatch(r"[a-z]{2}(-[A-Z]{2})?[.]json", parts[1])
                )
                or (
                    len(parts) >= 2
                    and parts[0] == "custom"
                    and relative.suffix.lower() in CUSTOM_SUFFIXES
                )
            )
            if allowed:
                available[relative.as_posix()] = source
        return available

    @staticmethod
    def _selected_backup_files(
        available: dict[str, Path],
        files: list[str] | None,
    ) -> list[str]:
        if files is None:
            selected = sorted(available)
        else:
            if not isinstance(files, list) or any(not isinstance(item, str) for item in files):
                raise ProjectError("Backup files must be a list of relative paths")
            selected = [Path(item).as_posix() for item in files]
        unknown = sorted(set(selected) - set(available))
        if unknown:
            raise ProjectError("Backup does not contain: " + ", ".join(unknown))
        if not selected:
            raise ProjectError("Backup contains no restorable files")
        return selected

    def preview_backup(
        self,
        name: str,
        *,
        files: list[str] | None = None,
    ) -> dict[str, Any]:
        """Compare a backup with the project without writing anything."""

        available = self._backup_sources(name)
        selected = self._selected_backup_files(available, files)
        entries: list[dict[str, Any]] = []
        for relative in selected:
            source = available[relative]
            destination = self.root / relative
            exists = destination.is_file()
            changed = not exists or hashlib.sha256(source.read_bytes()).digest() != hashlib.sha256(
                destination.read_bytes()
            ).digest()
            entries.append(
                {
                    "path": relative,
                    "size": source.stat().st_size,
                    "exists": exists,
                    "changed": changed,
                    "action": "create" if not exists else ("update" if changed else "unchanged"),
                }
            )
        return {
            "backup": name,
            "files": entries,
            "creates": sum(item["action"] == "create" for item in entries),
            "updates": sum(item["action"] == "update" for item in entries),
            "unchanged": sum(item["action"] == "unchanged" for item in entries),
        }

    def restore_backup(
        self,
        name: str,
        *,
        files: list[str] | None = None,
    ) -> dict[str, Any]:
        """Restore backed-up authored JSON, rolling back if validation fails.

        Backups are per-write file copies. Restoring does not delete records that
        were created after the backup; it restores the selected files. A recovery
        snapshot of the current state is returned in the result.
        """

        available = self._backup_sources(name)
        selected = self._selected_backup_files(available, files)
        created = [item for item in selected if not (self.root / item).exists()]
        snapshot = self.create_snapshot()
        try:
            for relative in selected:
                self._restore_file(available[relative], Path(relative))
            self.load()
        except Exception as exc:
            for relative in created:
                (self.root / relative).unlink(missing_ok=True)
            self._restore_snapshot(snapshot)
            try:
                self.load()
            except Exception:
                pass
            if isinstance(exc, ProjectError):
                raise
            raise ProjectError(f"Backup restore failed and was rolled back: {exc}") from exc
        return {
            "backup": name,
            "restored": selected,
            "recoverySnapshot": str(snapshot),
        }

    def load(self) -> None:
        if not self.root.is_dir():
            raise ProjectError(f"Project directory does not exist: {self.root}")
        project_path = self.project_file
        if not project_path.is_file():
            raise ProjectError(f"Not an OWVN project (missing project.json): {self.root}")
        raw = read_json(project_path)
        if not isinstance(raw, dict):
            raise ProjectError("project.json must contain an object")
        try:
            migrated = project_migrations.migrate(raw, str(project_path))
        except Exception as exc:
            raise ProjectError(str(exc)) from exc
        if migrated != raw:
            self._backup(project_path, "migration")
            atomic_write_json(project_path, migrated)
        try:
            project = Project.model_validate(migrated)
        except PydanticValidationError as exc:
            raise ValidationFailure(issues_from_pydantic(exc, "project.json")) from exc

        theme_path = self.root / "theme.json"
        if not theme_path.is_file():
            atomic_write_json(theme_path, dump(Theme()))
        try:
            theme = Theme.model_validate(read_json(theme_path))
        except PydanticValidationError as exc:
            raise ValidationFailure(issues_from_pydantic(exc, "theme.json")) from exc
        registry_path = self.root / "assets" / "registry.json"
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        if not registry_path.is_file():
            atomic_write_json(registry_path, dump(AssetRegistry()))
        try:
            assets = AssetRegistry.model_validate(read_json(registry_path))
        except PydanticValidationError as exc:
            raise ValidationFailure(issues_from_pydantic(exc, "assets/registry.json")) from exc
        self.theme = theme
        self.assets = assets

        bundle = ContentBundle()
        issues: list[Issue] = []
        for kind, record_type in CONTENT_KINDS.items():
            directory = self.content_dir / kind
            if not directory.is_dir():
                if kind in LEGACY_EMPTY_KINDS:
                    directory.mkdir(parents=True, exist_ok=True)
                else:
                    issues.append(
                        Issue("error", "content.missing_directory", f"Missing content/{kind}/ directory", str(directory))
                    )
                    continue
            records: list[Record] = []
            for path in sorted(directory.glob("*.json")):
                raw_record = read_json(path)
                if not isinstance(raw_record, dict):
                    issues.append(
                        Issue("error", "schema.invalid", "Record must be a JSON object", str(path))
                    )
                    continue
                try:
                    migrated_record = record_migrations.migrate(raw_record, str(path))
                except Exception as exc:
                    issues.append(Issue("error", "migration.failed", str(exc), str(path)))
                    continue
                if migrated_record != raw_record:
                    self._backup(path, "migration")
                    atomic_write_json(path, migrated_record)
                try:
                    record = record_type.model_validate(migrated_record)
                except PydanticValidationError as exc:
                    issues.extend(issues_from_pydantic(exc, str(path.relative_to(self.root))))
                    continue
                if path.stem != record.id:
                    issues.append(
                        Issue(
                            "error",
                            "content.filename_mismatch",
                            f"File name {path.name!r} does not match record id {record.id!r}",
                            str(path.relative_to(self.root)),
                        )
                    )
                records.append(record)
            setattr(bundle, kind, records)
        translations: dict[str, TranslationCatalog] = {}
        localization_dir = self.root / "localization"
        if localization_dir.is_dir():
            for path in sorted(localization_dir.glob("*.json")):
                if not re.fullmatch(r"[a-z]{2}(-[A-Z]{2})?", path.stem):
                    continue
                relative = path.relative_to(self.root).as_posix()
                try:
                    catalog = TranslationCatalog.model_validate(read_json(path))
                except PydanticValidationError as exc:
                    issues.extend(issues_from_pydantic(exc, relative))
                    continue
                if catalog.language != path.stem:
                    issues.append(
                        Issue(
                            "error",
                            "localization.language_mismatch",
                            f"Catalog says {catalog.language!r} but the file is {path.name!r}",
                            relative,
                        )
                    )
                    continue
                translations[path.stem] = catalog
        bundle.translations = translations
        issues.extend(
            validate_bundle(
                project,
                bundle,
                root=self.root,
                theme=theme,
                assets=assets,
            )
        )
        raise_for_errors(issues)
        self.project = project
        self.bundle = bundle
        self.translations = translations
        self.issues = issues

    @property
    def content_dir(self) -> Path:
        return self.root / "content"

    def custom_code_files(self) -> list[str]:
        """Return authored files that Ren'Py or Python can execute.

        Opening or validating a project never executes custom code. The RPC and
        CLI boundaries require an explicit acknowledgement before lint, tests,
        or a launch because all three run the generated build in the Ren'Py SDK.
        """

        custom = self.root / "custom"
        if not custom.is_dir():
            return []
        return sorted(
            path.relative_to(self.root).as_posix()
            for path in custom.rglob("*")
            if path.is_file() and path.suffix.lower() in {".py", ".rpy"}
        )

    def summary(self) -> dict[str, Any]:
        if self.project is None:
            raise ProjectError("Project is not loaded")
        return {
            "id": self.project.id,
            "name": self.project.name,
            "contentVersion": self.project.content_version,
            "startDialogue": self.project.start_dialogue,
            "startScene": self.project.start_scene,
            "startLocation": self.project.start_location,
            "clock": self.project.settings.clock.model_dump(by_alias=True),
            "startingMoney": self.project.settings.starting_money,
            "engine": self.project.engine.model_dump(by_alias=True),
            "themeName": self.theme.name,
            "counts": self.bundle.counts(),
            "assets": {
                "total": len(self.assets.assets),
                "images": sum(1 for asset in self.assets.assets if asset.kind == "image"),
                "audio": sum(1 for asset in self.assets.assets if asset.kind == "audio"),
                "fonts": sum(1 for asset in self.assets.assets if asset.kind == "font"),
            },
            "customCode": self.custom_code_files(),
            "translations": [
                {
                    "language": language,
                    "lineCount": len(catalog.lines),
                    "translatedCount": sum(
                        1 for line in catalog.lines if line.translation.strip()
                    ),
                }
                for language, catalog in sorted(self.translations.items())
            ],
            "warnings": [issue.format() for issue in self.issues if issue.severity == "warning"],
        }

    def preview_localization(
        self, source: Path | str, *, language: str | None = None
    ) -> dict[str, Any]:
        if self.project is None:
            raise ProjectError("Project is not loaded")
        from .localization import preview_localization

        return preview_localization(self.bundle, source, language=language)

    def import_localization(
        self, source: Path | str, *, language: str | None = None
    ) -> dict[str, Any]:
        if self.project is None:
            raise ProjectError("Project is not loaded")
        from .localization import catalog_from_file, preview_localization

        preview = preview_localization(self.bundle, source, language=language)
        if preview["invalid"] or preview["duplicateCount"]:
            detail = preview["invalid"][0]["message"] if preview["invalid"] else "duplicate lineId"
            raise ProjectError(f"Localization import cannot be applied: {detail}")
        language = preview["language"]
        if not language:
            raise ProjectError("Localization import needs a target language")
        catalog = catalog_from_file(self.bundle, source, language=language)
        target = self.root / "localization" / f"{language}.json"
        backup = self._backup(target, "localization")
        old_catalog = self.translations.get(language)
        atomic_write_json(target, dump(catalog))
        self.translations = {**self.translations, language: catalog}
        self.bundle.translations = dict(self.translations)
        try:
            issues = self._validation()
            raise_for_errors(issues)
            self.issues = issues
            self.save_project()
        except BaseException:
            if old_catalog is None:
                self.translations.pop(language, None)
            else:
                self.translations[language] = old_catalog
            self.bundle.translations = dict(self.translations)
            if backup is not None:
                shutil.copy2(backup, target)
            else:
                target.unlink(missing_ok=True)
            raise
        return {
            "preview": preview,
            "language": language,
            "path": str(target),
            "backup": str(backup) if backup is not None else None,
            "contentVersion": self.project.content_version,
        }

    def audit(self) -> dict[str, Any]:
        """Report project warnings without modifying or rebuilding anything."""

        if self.project is None:
            raise ProjectError("Project is not loaded")
        issues = list(self.issues)

        def normalize(value: str) -> str:
            return value.replace("\\", "/").removeprefix("assets/")

        referenced = {
            normalize(reference)
            for reference, _label, _where in asset_references(
                self.project, self.bundle, self.theme
            )
        }
        registered = {normalize(asset.path) for asset in self.assets.assets}
        for asset in self.assets.assets:
            if normalize(asset.path) not in referenced:
                issues.append(
                    Issue(
                        "warning",
                        "asset.orphan",
                        f"Asset {asset.id!r} is registered but not referenced by authored content",
                        f"assets/registry.json#{asset.id}",
                    )
                )
        assets_root = self.root / "assets"
        if assets_root.is_dir():
            for path in sorted(assets_root.rglob("*")):
                if not path.is_file() or path.name == "registry.json":
                    continue
                relative = path.relative_to(assets_root).as_posix()
                if relative not in registered:
                    issues.append(
                        Issue(
                            "warning",
                            "asset.unregistered_file",
                            f"Asset file {relative!r} is not registered",
                            f"assets/{relative}",
                        )
                    )

        backups = self.list_backups()
        errors = sum(issue.severity == "error" for issue in issues)
        warnings = sum(issue.severity == "warning" for issue in issues)
        return {
            "ok": errors == 0,
            "issues": [
                {
                    "severity": issue.severity,
                    "code": issue.code,
                    "message": issue.message,
                    "path": issue.path,
                }
                for issue in issues
            ],
            "counts": {"errors": errors, "warnings": warnings},
            "assets": {
                "registered": len(self.assets.assets),
                "referenced": len(referenced & registered),
            },
            "backups": {
                "count": len(backups),
                "bytes": sum(item["size"] for item in backups),
            },
        }

    @contextmanager
    def lock(self, *, timeout: float = 5.0) -> Iterator[None]:
        metadata = self.root / ".owvn"
        metadata.mkdir(parents=True, exist_ok=True)
        lock_path = metadata / "lock"
        token = uuid.uuid4().hex
        deadline = time.monotonic() + timeout
        while True:
            try:
                fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump({"pid": os.getpid(), "token": token, "started": _utc_stamp()}, handle)
                break
            except FileExistsError:
                owner: dict[str, Any] = {}
                try:
                    owner = read_json(lock_path)
                except ProjectError:
                    pass
                owner_pid = int(owner.get("pid", 0) or 0)
                if owner_pid and not _pid_alive(owner_pid):
                    lock_path.unlink(missing_ok=True)
                    continue
                if time.monotonic() >= deadline:
                    raise ProjectError(
                        f"Project is locked by process {owner_pid or 'unknown'}: {lock_path}"
                    )
                time.sleep(0.1)
        try:
            yield
        finally:
            try:
                current = read_json(lock_path)
                if current.get("token") == token:
                    lock_path.unlink(missing_ok=True)
            except ProjectError:
                pass

    def _candidate_bundle(self) -> ContentBundle:
        return ContentBundle(
            characters=list(self.bundle.characters),
            locations=list(self.bundle.locations),
            variables=list(self.bundle.variables),
            dialogues=list(self.bundle.dialogues),
            events=list(self.bundle.events),
            quests=list(self.bundle.quests),
            items=list(self.bundle.items),
            relationships=list(self.bundle.relationships),
            scenes=list(self.bundle.scenes),
            endings=list(self.bundle.endings),
            schedules=list(self.bundle.schedules),
            encounters=list(self.bundle.encounters),
            actions=list(self.bundle.actions),
            clues=list(self.bundle.clues),
            sprites=list(self.bundle.sprites),
        )

    def _validation(
        self,
        project: Project | None = None,
        bundle: ContentBundle | None = None,
        *,
        theme: Theme | None = None,
        assets: AssetRegistry | None = None,
    ) -> list[Issue]:
        return validate_bundle(
            project or self.project,
            bundle or self.bundle,
            root=self.root,
            theme=theme or self.theme,
            assets=assets or self.assets,
        )

    def save_project(self, project: Project | None = None, *, bump_content: bool = True) -> None:
        target = project or self.project
        if target is None:
            raise ProjectError("Project is not loaded")
        raise_for_errors(self._validation(target))
        self._backup(self.project_file, "project")
        if bump_content:
            target.content_version += 1
        atomic_write_json(self.project_file, dump(target))
        self.project = target

    def save_theme(self, theme: Theme) -> None:
        if self.project is None:
            raise ProjectError("Project is not loaded")
        raise_for_errors(self._validation(theme=theme))
        self._backup(self.root / "theme.json", "theme")
        atomic_write_json(self.root / "theme.json", dump(theme))
        self.theme = theme
        self.save_project()

    def _write_assets(self, registry: AssetRegistry) -> None:
        raise_for_errors(self._validation(assets=registry))
        self._backup(self.root / "assets" / "registry.json", "assets")
        atomic_write_json(self.root / "assets" / "registry.json", dump(registry))
        self.assets = registry
        self.save_project()

    def import_asset(
        self,
        source: Path | str,
        *,
        name: str | None = None,
        kind: str | None = None,
        tags: list[str] | None = None,
        description: str = "",
    ) -> Asset:
        if self.project is None:
            raise ProjectError("Project is not loaded")
        registry, asset = import_asset_file(
            self.root,
            self.assets,
            source,
            name=name,
            kind=kind,
            tags=tags,
            description=description,
        )
        if registry is not self.assets:
            self._write_assets(registry)
        return asset

    def delete_asset(self, asset_id: str) -> Asset:
        if self.project is None:
            raise ProjectError("Project is not loaded")
        asset = self.assets.by_id(asset_id)
        if asset is None:
            raise ProjectError(f"Unknown asset: {asset_id}")
        references = []
        for reference, label, where in asset_references(self.project, self.bundle, self.theme):
            normalized = reference.replace("\\", "/").removeprefix("assets/")
            if normalized == asset.path:
                references.append(
                    Issue("error", "asset.in_use", f"{label} uses asset {asset_id!r}", where)
                )
        if references:
            raise ValidationFailure(references)
        registry, asset = remove_asset_file(self.root, self.assets, asset_id)
        self._write_assets(registry)
        return asset

    def save_record(self, kind: str, record: Record) -> Path:
        if kind not in CONTENT_KINDS:
            raise ProjectError(f"Unknown content kind: {kind}")
        expected = CONTENT_KINDS[kind]
        if not isinstance(record, expected):
            raise ProjectError(f"Record does not match content/{kind}/")
        if self.project is None:
            raise ProjectError("Project is not loaded")
        candidate = self._candidate_bundle()
        destination = getattr(candidate, kind)
        destination[:] = [item for item in destination if item.id != record.id] + [record]
        destination.sort(key=lambda item: item.id)
        raise_for_errors(self._validation(bundle=candidate))
        path = self.content_dir / kind / f"{record.id}.json"
        self._backup(path, f"{kind}-{record.id}")
        atomic_write_json(path, dump(record))
        setattr(self.bundle, kind, destination)
        self.save_project()
        return path

    def delete_record(self, kind: str, record_id: str) -> None:
        if kind not in CONTENT_KINDS:
            raise ProjectError(f"Unknown content kind: {kind}")
        path = self.content_dir / kind / f"{record_id}.json"
        if not path.is_file():
            raise ProjectError(f"Record does not exist: {kind}/{record_id}")
        candidate = self._candidate_bundle()
        destination = getattr(candidate, kind)
        destination[:] = [item for item in destination if item.id != record_id]
        raise_for_errors(self._validation(bundle=candidate))
        self._backup(path, f"delete-{kind}-{record_id}")
        path.unlink()
        setattr(self.bundle, kind, destination)
        self.save_project()

    def _refactor_targets(
        self,
        project: Project,
        bundle: ContentBundle,
        theme: Theme,
        translations: dict[str, TranslationCatalog],
    ) -> dict[Path, dict[str, Any]]:
        targets: dict[Path, dict[str, Any]] = {
            self.project_file: dump(project),
            self.root / "theme.json": dump(theme),
        }
        for kind in CONTENT_KINDS:
            for record in getattr(bundle, kind):
                targets[self.content_dir / kind / f"{record.id}.json"] = dump(record)
        for language, catalog in sorted(translations.items()):
            targets[self.root / "localization" / f"{language}.json"] = dump(catalog)
        return targets

    def apply_refactor(
        self,
        project: Project,
        bundle: ContentBundle,
        theme: Theme,
        translations: dict[str, TranslationCatalog],
        *,
        expected_content_version: int,
        reason: str = "refactor",
    ) -> dict[str, Any]:
        """Commit a batch replacement as one atomic, backup-first transaction.

        The caller has already validated *bundle* and *theme*. Every changed
        file is selected from disk first so stable ids, file names, and
        unrelated fields are byte-preserved. One backup folder captures the
        previous state, the content version is bumped exactly once, the store
        is reloaded, the live project is re-validated, and any failure puts
        the previous bytes back before raising.
        """

        if self.project is None:
            raise ProjectError("Project is not loaded")
        if self.project.content_version != expected_content_version:
            raise ProjectError(
                "The project changed since this refactor was previewed. Preview again."
            )
        candidate_project = project.model_copy(deep=True)
        candidate_project.content_version = self.project.content_version + 1
        candidate_bundle = copy.deepcopy(bundle)
        candidate_theme = theme.model_copy(deep=True)
        candidate_translations = copy.deepcopy(translations)
        candidate_bundle.translations = dict(candidate_translations)
        raise_for_errors(
            self._validation(
                candidate_project,
                candidate_bundle,
                theme=candidate_theme,
                assets=self.assets,
            )
        )
        proposed = self._refactor_targets(
            candidate_project,
            candidate_bundle,
            candidate_theme,
            candidate_translations,
        )
        previous: dict[Path, bytes | None] = {}
        for path, payload in proposed.items():
            current = path.read_bytes() if path.is_file() else None
            encoded = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)
            updated = (encoded + "\n").encode("utf-8")
            if updated != current:
                previous[path] = current
        if not previous:
            raise ProjectError("This refactor has no file changes to apply")
        ordered = sorted(previous, key=lambda item: item.as_posix())
        backup = self._backup_paths(ordered, reason)
        try:
            for path in ordered:
                atomic_write_json(path, proposed[path])
            self.load()
            raise_for_errors(self._validation())
        except Exception:
            for path, payload in previous.items():
                if payload is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(payload)
            try:
                self.load()
            except Exception:
                pass
            raise
        return {
            "reason": reason,
            "files": [path.relative_to(self.root).as_posix() for path in ordered],
            "backup": str(backup) if backup is not None else None,
            "backupName": backup.name if backup is not None else None,
            "contentVersion": self.project.content_version if self.project else None,
        }

    def validate(self) -> list[Issue]:
        if self.project is None:
            raise ProjectError("Project is not loaded")
        return self._validation()

    def create_snapshot(self) -> Path:
        """Copy authored JSON and custom code (not assets) into a recovery folder."""
        destination = self.root / ".owvn" / "snapshots" / _utc_stamp()
        destination.mkdir(parents=True, exist_ok=False)
        atomic_write_json(destination / "project.json", dump(self.project))
        for kind in CONTENT_KINDS:
            source = self.content_dir / kind
            if source.is_dir():
                shutil.copytree(source, destination / "content" / kind)
        custom = self.root / "custom"
        if custom.is_dir():
            shutil.copytree(custom, destination / "custom")
        localization = self.root / "localization"
        if localization.is_dir():
            shutil.copytree(localization, destination / "localization")
        atomic_write_json(destination / "theme.json", dump(self.theme))
        atomic_write_json(destination / "assets-registry.json", dump(self.assets))
        return destination

    @property
    def metadata_dir(self) -> Path:
        return self.root / ".owvn"

    @property
    def default_output(self) -> Path:
        return self.root / "build" / "dev"
