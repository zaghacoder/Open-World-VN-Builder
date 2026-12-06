init -100 python in owvn_content:
    _constant = True

    import hashlib
    import json

    def _load(name):
        with renpy.open_file("owvn_content/" + name, encoding="utf-8") as handle:
            return json.load(handle)

    manifest = _load("manifest.json")
    settings = manifest.get("settings") or {}
    theme = _load("theme.json")
    assets = _load("assets.json")
    start_location = manifest.get("startLocation")
    characters = _load("characters.json")
    locations = _load("locations.json")
    variables = _load("variables.json")
    dialogues = _load("dialogues.json")
    scenes = _load("scenes.json")
    events = _load("events.json")
    endings = _load("endings.json")
    schedules = _load("schedules.json")
    encounters = _load("encounters.json")
    actions = _load("actions.json")
    clues = _load("clues.json")
    quests = _load("quests.json")
    items = _load("items.json")
    relationships = _load("relationships.json")
    sprites = _load("sprites.json")
    translations = _load("translations.json")

    if manifest.get("format") != "owvn.content-pack":
        raise Exception("OWVN content pack has an unknown format.")
    if manifest.get("formatVersion") != 1:
        raise Exception("OWVN content pack format version is not supported.")
    if manifest.get("engine") != {"name": "renpy", "version": "8.5.3"}:
        raise Exception("OWVN content pack was built for a different engine version.")

    _records = {
        "characters": characters,
        "locations": locations,
        "variables": variables,
        "dialogues": dialogues,
        "scenes": scenes,
        "events": events,
        "endings": endings,
        "schedules": schedules,
        "encounters": encounters,
        "actions": actions,
        "clues": clues,
        "quests": quests,
        "items": items,
        "relationships": relationships,
        "sprites": sprites,
    }
    _counts = manifest.get("counts") or {}
    for _kind, _items in _records.items():
        if _counts.get(_kind) != len(_items):
            raise Exception("OWVN content pack count mismatch for " + _kind)

    _payload = {
        "projectId": manifest.get("projectId"),
        "projectName": manifest.get("projectName"),
        "contentVersion": manifest.get("contentVersion"),
        "settings": settings,
        "theme": theme,
        "assets": assets,
        "startLocation": start_location,
        "translations": translations,
        "characters": characters,
        "locations": locations,
        "variables": variables,
        "dialogues": dialogues,
        "scenes": scenes,
        "events": events,
        "endings": endings,
        "schedules": schedules,
        "encounters": encounters,
        "actions": actions,
        "clues": clues,
        "quests": quests,
        "items": items,
        "relationships": relationships,
        "sprites": sprites,
    }
    _canonical = json.dumps(_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    _actual_hash = hashlib.sha256(_canonical.encode("utf-8")).hexdigest()
    if _actual_hash != manifest.get("contentHash"):
        raise Exception("OWVN content pack integrity check failed.")
