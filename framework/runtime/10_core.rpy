default quick_menu = True

init -50 python:
    def _owvn_compare(op, actual, expected):
        if op == "==":
            return actual == expected
        if op == "!=":
            return actual != expected
        try:
            if op == ">":
                return actual > expected
            if op == ">=":
                return actual >= expected
            if op == "<":
                return actual < expected
            if op == "<=":
                return actual <= expected
        except TypeError:
            return False
        return False

    def _owvn_relationship_definition(character, dimension):
        for definition in owvn_content.relationships:
            if definition["character"] == character and definition["dimension"] == dimension:
                return definition
        return None

    OWVN_SAVE_SCHEMA = 2
    _OWVN_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    _OWVN_LANGUAGE_NAMES = {
        "ar": "العربية",
        "de": "Deutsch",
        "en": "English",
        "es": "Español",
        "fr": "Français",
        "it": "Italiano",
        "ja": "日本語",
        "ko": "한국어",
        "pl": "Polski",
        "pt": "Português",
        "pt-BR": "Português (Brasil)",
        "ru": "Русский",
        "tr": "Türkçe",
        "uk": "Українська",
        "zh": "中文",
        "zh-TW": "繁體中文",
    }
    _OWVN_TRANSLATION_INDEX = {}

    def owvn_languages():
        return sorted((getattr(owvn_content, "translations", None) or {}).keys())

    def owvn_language():
        current = getattr(persistent, "owvn_language", None)
        if current and current in owvn_languages():
            return current
        return None

    def owvn_language_name(code):
        if not code:
            return "Original"
        return _OWVN_LANGUAGE_NAMES.get(code, code.upper())

    def owvn_set_language(code):
        persistent.owvn_language = code if code in owvn_languages() else None
        renpy.restart_interaction()

    def _owvn_translation_index(language):
        cached = _OWVN_TRANSLATION_INDEX.get(language)
        if cached is not None:
            return cached
        catalog = (getattr(owvn_content, "translations", None) or {}).get(language) or {}
        index = {}
        for line in catalog.get("lines", []):
            translation = line.get("translation") or ""
            if translation.strip():
                index[line.get("lineId")] = translation
        _OWVN_TRANSLATION_INDEX[language] = index
        return index

    def owvn_t(line_id, source):
        language = owvn_language()
        if not language:
            return source
        return _owvn_translation_index(language).get(line_id) or source
    _OWVN_DAYPARTS = {
        "morning": (300, 720),
        "afternoon": (720, 1020),
        "evening": (1020, 1260),
        "night": (1260, 1440),
    }

    def _owvn_clock():
        clock = owvn_state.setdefault("clock", {})
        clock.setdefault("day", int((owvn_content.settings.get("clock") or {}).get("startDay", 1)))
        clock.setdefault("weekday", _OWVN_WEEKDAYS.index((owvn_content.settings.get("clock") or {}).get("startWeekday", "monday")))
        clock.setdefault("minute", int((owvn_content.settings.get("clock") or {}).get("startMinute", 480)))
        return clock

    def owvn_weekday():
        return _OWVN_WEEKDAYS[_owvn_clock().get("weekday", 0) % 7]

    def owvn_minute():
        return int(_owvn_clock().get("minute", 0))

    def owvn_daypart():
        minute = owvn_minute()
        for name in ("morning", "afternoon", "evening"):
            start, end = _OWVN_DAYPARTS[name]
            if start <= minute < end:
                return name
        return "night"

    def owvn_clock_total():
        clock = _owvn_clock()
        return (int(clock.get("day", 1)) - 1) * 1440 + int(clock.get("minute", 0))

    def owvn_clock_label():
        clock = _owvn_clock()
        minute = int(clock.get("minute", 0))
        return "%s, Day %d - %02d:%02d" % (
            owvn_weekday().capitalize(),
            int(clock.get("day", 1)),
            minute // 60,
            minute % 60,
        )

    def owvn_advance_minutes(minutes):
        clock = _owvn_clock()
        minutes = int(minutes)
        if minutes <= 0:
            return clock
        old_day = int(clock.get("day", 1))
        total = old_day * 1440 + int(clock.get("minute", 0)) + minutes
        day, minute = divmod(total, 1440)
        day = max(1, day)
        if day > old_day:
            for crossed in range(old_day + 1, day + 1):
                clock["day"] = crossed
                clock["minute"] = 0
                clock["weekday"] = (int(clock.get("weekday", 0)) + 1) % 7
                _owvn_daily_tick()
        clock["day"] = day
        clock["minute"] = minute
        if day == old_day:
            clock["weekday"] = int(clock.get("weekday", 0)) % 7
        return clock

    _OWVN_CONDITION_MAX_DEPTH = 16

    def _owvn_condition_met(condition, depth=0):
        # Ren'Py aliases dict to RevertableDict in this store; JSON-loaded
        # content packs contain plain dicts, so do not use isinstance(..., dict).
        if not hasattr(condition, "get") or depth > _OWVN_CONDITION_MAX_DEPTH:
            return False
        kind = condition.get("type")
        if kind in ("all", "any", "not"):
            children = condition.get("children") or []
            if not children:
                return False
            if kind == "all":
                return all(_owvn_condition_met(child, depth + 1) for child in children)
            if kind == "any":
                return any(_owvn_condition_met(child, depth + 1) for child in children)
            return not _owvn_condition_met(children[0], depth + 1)
        op = condition.get("op", "==")
        if kind == "variable":
            actual = owvn_variables.get(condition.get("variable"))
            return _owvn_compare(op, actual, condition.get("value"))
        if kind == "quest":
            quest = owvn_state.get("quests", {}).get(condition.get("quest"), {})
            return _owvn_compare(op, quest.get("stage"), condition.get("stage"))
        if kind == "item":
            actual = owvn_state.get("inventory", {}).get(condition.get("item"), 0)
            return _owvn_compare(op, actual, condition.get("value"))
        if kind == "relationship":
            actual = (
                owvn_state.get("relationships", {})
                .get(condition.get("character"), {})
                .get(condition.get("dimension"), 0)
            )
            return _owvn_compare(op, actual, condition.get("value"))
        if kind == "time":
            weekday = condition.get("weekday")
            if weekday and owvn_weekday() != weekday:
                return False
            daypart = condition.get("daypart")
            return not daypart or owvn_daypart() == daypart
        if kind == "money":
            return _owvn_compare(op, owvn_state.get("money", 0), condition.get("value"))
        if kind == "clue":
            found = owvn_has_clue(condition.get("clue"))
            return _owvn_compare(op, found, True)
        return False

    def owvn_conditions_met(conditions):
        if conditions is None:
            return True
        if isinstance(conditions, (list, tuple)):
            return all(_owvn_condition_met(condition) for condition in conditions)
        return _owvn_condition_met(conditions)

    def owvn_unlocked_endings():
        unlocked = getattr(persistent, "owvn_endings", None)
        if unlocked is None:
            persistent.owvn_endings = set()
            return set()
        return set(unlocked)

    def owvn_begin():
        owvn_state["started"] = True
        owvn_state["content_version"] = owvn_content.manifest["contentVersion"]
        owvn_state["schema_version"] = OWVN_SAVE_SCHEMA
        owvn_state["last_node"] = None
        owvn_state["last_line"] = None
        owvn_state["scene"] = None
        owvn_state["scene_step"] = None
        owvn_state["ending"] = None
        owvn_state["endings"] = []
        owvn_state["choices"] = []
        settings = owvn_content.settings or {}
        clock_settings = settings.get("clock") or {}
        owvn_state["clock"] = {
            "day": int(clock_settings.get("startDay", 1)),
            "weekday": _OWVN_WEEKDAYS.index(clock_settings.get("startWeekday", "monday")),
            "minute": int(clock_settings.get("startMinute", 480)),
        }
        owvn_state["money"] = int(settings.get("startingMoney", 0))
        owvn_state["location"] = owvn_content.start_location
        if not owvn_state["location"] and owvn_content.locations:
            owvn_state["location"] = owvn_content.locations[0]["id"]
        owvn_state["encounters"] = {}
        owvn_state["quests"] = {}
        for quest in owvn_content.quests:
            stage = next(
                (item for item in quest.get("stages", []) if item["id"] == quest["initialStage"]),
                None,
            )
            owvn_state["quests"][quest["id"]] = {
                "stage": quest["initialStage"],
                "state": (stage or {}).get("outcome", "active"),
            }
        owvn_state["inventory"] = {}
        for item in owvn_content.items:
            quantity = int(item.get("initialQuantity", 0))
            if quantity:
                owvn_state["inventory"][item["id"]] = (
                    quantity if item.get("stackable", True) else min(1, quantity)
                )
        owvn_state["relationships"] = {}
        for relationship in owvn_content.relationships:
            character = relationship["character"]
            owvn_state["relationships"].setdefault(character, {})
            owvn_state["relationships"][character][relationship["dimension"]] = relationship["initial"]
        owvn_state["events"] = {}
        owvn_state["actions"] = {}
        owvn_state["clues"] = {}
        _owvn_seed_clues()
        owvn_ensure_accessibility()
        owvn_enter_location(owvn_state.get("location"))

    def owvn_visit(node_id):
        owvn_state["last_node"] = node_id

    def owvn_say(line_id):
        owvn_state["last_line"] = line_id

    def owvn_choose(choice_id, line_id=None):
        owvn_state["choices"].append(choice_id)
        owvn_state["last_line"] = line_id

    def owvn_scene_begin(scene_id, location_id=None):
        owvn_state["scene"] = scene_id
        owvn_state["scene_step"] = None
        if location_id:
            owvn_state["location"] = location_id
        owvn_present_scene(scene_id, location_id)

    def owvn_scene_step(scene_id, step_id):
        owvn_state["scene"] = scene_id
        owvn_state["scene_step"] = step_id

    def _owvn_location_definition(location_id):
        for location in owvn_content.locations:
            if location["id"] == location_id:
                return location
        return None

    def owvn_character_name(character_id):
        for character in owvn_content.characters:
            if character["id"] == character_id:
                return character.get("name", character_id)
        return character_id

    def owvn_location():
        return owvn_state.get("location")

    def owvn_location_name(location_id=None):
        location = _owvn_location_definition(location_id or owvn_state.get("location"))
        return location.get("name", location["id"]) if location else "Nowhere"

    def owvn_can_travel(destination):
        if not destination or destination == owvn_state.get("location"):
            return False
        location = _owvn_location_definition(owvn_state.get("location"))
        if location is None:
            return False
        return destination in location.get("connections", [])

    def owvn_travel_minutes(destination):
        location = _owvn_location_definition(destination)
        return int(location.get("travelMinutes", 0)) if location else 0

    def owvn_travel(destination):
        if not owvn_can_travel(destination):
            return False
        minutes = owvn_travel_minutes(destination)
        owvn_state["location"] = destination
        owvn_advance_minutes(minutes)
        owvn_enter_location(destination)
        return True

    def owvn_test_travel(destination):
        return owvn_travel(destination)

    def _owvn_schedule_active(schedule):
        if schedule.get("conditions") and not owvn_conditions_met(schedule["conditions"]):
            return False
        weekdays = schedule.get("weekdays") or []
        if weekdays and owvn_weekday() not in weekdays:
            return False
        minute = owvn_minute()
        start = int(schedule.get("startMinute", 0))
        end = int(schedule.get("endMinute", 0))
        if start < end:
            return start <= minute < end
        return minute >= start or minute < end

    def owvn_npcs_at(location_id):
        present = set()
        for schedule in owvn_content.schedules:
            if schedule.get("location") != location_id:
                continue
            if _owvn_schedule_active(schedule):
                present.add(schedule["character"])
        return sorted(present)

    def owvn_npc_present(character, location_id):
        schedules = [item for item in owvn_content.schedules if item.get("character") == character]
        if not schedules:
            return True
        return any(
            item.get("location") == location_id and _owvn_schedule_active(item)
            for item in schedules
        )

    def owvn_npc_schedule(character):
        active = [
            item for item in owvn_content.schedules
            if item.get("character") == character and _owvn_schedule_active(item)
        ]
        active.sort(key=lambda item: (-item.get("priority", 0), item["id"]))
        return active[0] if active else None

    def _owvn_item_definition(item_id):
        for item in owvn_content.items:
            if item["id"] == item_id:
                return item
        return None

    def owvn_item_count(item_id):
        return int(owvn_state.get("inventory", {}).get(item_id, 0))

    def owvn_give_item(item_id, quantity=1):
        item = _owvn_item_definition(item_id)
        if item is None:
            return False
        quantity = max(0, int(quantity))
        if not quantity:
            return False
        current = owvn_item_count(item_id)
        if item.get("stackable", True):
            owvn_state["inventory"][item_id] = current + quantity
        else:
            owvn_state["inventory"][item_id] = min(1, current + quantity)
        return True

    def owvn_remove_item(item_id, quantity=1):
        quantity = max(0, int(quantity))
        remaining = owvn_item_count(item_id) - quantity
        if remaining > 0:
            owvn_state["inventory"][item_id] = remaining
        else:
            owvn_state["inventory"].pop(item_id, None)
        return True

    def owvn_money():
        return int(owvn_state.get("money", 0))

    def owvn_add_money(amount):
        owvn_state["money"] = max(0, owvn_money() + int(amount))
        return owvn_money()

    def owvn_can_afford(amount):
        return owvn_money() >= int(amount)

    def owvn_spend_money(amount):
        amount = int(amount)
        if amount < 0 or not owvn_can_afford(amount):
            return False
        owvn_state["money"] = owvn_money() - amount
        return True

    def owvn_buy_item(item_id, quantity=1):
        item = _owvn_item_definition(item_id)
        quantity = max(1, int(quantity))
        if item is None:
            return False
        if not item.get("stackable", True):
            if quantity != 1 or owvn_item_count(item_id):
                return False
        cost = int(item.get("value", 0)) * quantity
        if not owvn_spend_money(cost):
            return False
        owvn_give_item(item_id, quantity)
        return True

    def owvn_sell_item(item_id, quantity=1):
        item = _owvn_item_definition(item_id)
        quantity = max(1, int(quantity))
        if item is None or owvn_item_count(item_id) < quantity:
            return False
        owvn_remove_item(item_id, quantity)
        owvn_add_money(int(item.get("value", 0)) * quantity)
        return True

    def owvn_inventory_value():
        return sum(
            int((_owvn_item_definition(item_id) or {}).get("value", 0)) * count
            for item_id, count in owvn_state.get("inventory", {}).items()
        )

    def _owvn_quest_definition(quest_id):
        for quest in owvn_content.quests:
            if quest["id"] == quest_id:
                return quest
        return None

    def _owvn_quest_stage_definition(quest_id, stage_id):
        quest = _owvn_quest_definition(quest_id)
        if quest is None:
            return None
        for stage in quest.get("stages", []):
            if stage["id"] == stage_id:
                return stage
        return None

    def owvn_set_quest_stage(quest_id, stage_id):
        stage = _owvn_quest_stage_definition(quest_id, stage_id)
        quest = owvn_state["quests"].setdefault(
            quest_id, {"stage": stage_id, "state": "active"}
        )
        quest["stage"] = stage_id
        quest["state"] = (stage or {}).get("outcome", "active")
        return quest

    def owvn_quest_status(quest_id):
        return owvn_state.get("quests", {}).get(quest_id, {}).get("state", "active")

    def owvn_quest_stage(quest_id):
        return owvn_state.get("quests", {}).get(quest_id, {}).get("stage")

    def owvn_quest_stage_name(quest_id):
        stage = _owvn_quest_stage_definition(quest_id, owvn_quest_stage(quest_id))
        return stage.get("name", "") if stage else ""

    def owvn_quest_counts():
        counts = {"active": 0, "complete": 0, "failed": 0}
        for quest in owvn_content.quests:
            status = owvn_quest_status(quest["id"])
            counts[status] = counts.get(status, 0) + 1
        return counts

    def owvn_encounter(encounter_id):
        for encounter in owvn_content.encounters:
            if encounter["id"] == encounter_id:
                return encounter
        return None

    def owvn_encounter_ready(encounter):
        if encounter.get("once") and owvn_state.get("encounters", {}).get(encounter["id"]):
            return False
        if encounter.get("location") != owvn_state.get("location"):
            return False
        if encounter.get("character") and not owvn_npc_present(
            encounter["character"], encounter.get("location")
        ):
            return False
        if encounter.get("conditions") and not owvn_conditions_met(encounter["conditions"]):
            return False
        cooldown = int(encounter.get("cooldownMinutes", 0))
        record = owvn_state.get("encounters", {}).get(encounter["id"])
        if cooldown and record:
            return owvn_clock_total() - int(record.get("lastTotal", 0)) >= cooldown
        return True

    def owvn_pick_encounter(location_id=None):
        candidates = [
            item for item in owvn_content.encounters
            if location_id is None or item.get("location") == location_id
        ]
        candidates = [item for item in candidates if owvn_encounter_ready(item)]
        candidates.sort(key=lambda item: (-item.get("priority", 0), item["id"]))
        return candidates[0] if candidates else None

    def owvn_mark_encounter(encounter_id):
        record = owvn_state.setdefault("encounters", {}).setdefault(encounter_id, {})
        record["count"] = int(record.get("count", 0)) + 1
        record["lastTotal"] = owvn_clock_total()
        return record

    def owvn_relationship(character, dimension):
        return int(
            owvn_state.get("relationships", {}).get(character, {}).get(dimension, 0)
        )

    def owvn_apply_effect(effect):
        kind = effect.get("type")
        if kind == "set_variable":
            owvn_variables[effect["variable"]] = effect.get("value")
        elif kind == "add_variable":
            owvn_variables[effect["variable"]] = (
                owvn_variables.get(effect["variable"], 0) + effect.get("value", 0)
            )
        elif kind == "set_quest_stage":
            owvn_set_quest_stage(effect["quest"], effect["stage"])
        elif kind == "give_item":
            owvn_give_item(effect["item"], effect.get("quantity", 1))
        elif kind == "remove_item":
            owvn_remove_item(effect["item"], effect.get("quantity", 1))
        elif kind == "advance_time":
            owvn_advance_minutes(effect.get("minutes", 0))
        elif kind == "change_money":
            owvn_add_money(effect.get("value", 0))
        elif kind == "change_relationship":
            character = effect["character"]
            dimension = effect["dimension"]
            values = owvn_state["relationships"].setdefault(character, {})
            definition = _owvn_relationship_definition(character, dimension)
            value = values.get(dimension, 0) + effect.get("value", 0)
            if definition:
                value = max(definition["minimum"], min(definition["maximum"], value))
            values[dimension] = value
        elif kind == "play_music":
            owvn_play_music(effect.get("asset"), effect.get("fadeSeconds"))
        elif kind == "stop_music":
            owvn_stop_music(effect.get("fadeSeconds"))
        elif kind == "play_sound":
            owvn_play_sound(effect.get("asset"))
        elif kind == "discover_clue":
            owvn_discover_clue(effect.get("clue"))

    def owvn_dispatch_events(trigger):
        events = [event for event in owvn_content.events if event.get("trigger") == trigger]
        events.sort(key=lambda event: (-event.get("priority", 0), event["id"]))
        for event in events:
            if event.get("once") and event["id"] in owvn_state["events"]:
                continue
            if not owvn_conditions_met(event.get("conditions")):
                continue
            owvn_state["events"][event["id"]] = True
            for effect in event.get("effects", []):
                owvn_apply_effect(effect)

    def owvn_resolve_ending():
        candidates = sorted(
            owvn_content.endings,
            key=lambda ending: (-ending.get("priority", 0), ending["id"]),
        )
        for ending in candidates:
            if not owvn_conditions_met(ending.get("conditions", [])):
                continue
            owvn_state["ending"] = ending["id"]
            if ending["id"] not in owvn_state["endings"]:
                owvn_state["endings"].append(ending["id"])
            unlocked = owvn_unlocked_endings()
            unlocked.add(ending["id"])
            persistent.owvn_endings = unlocked
            for effect in ending.get("effects", []):
                owvn_apply_effect(effect)
            return ending
        return None

    def owvn_finish_story():
        return owvn_resolve_ending()

    def owvn_current_ending():
        ending_id = owvn_state.get("ending")
        if not ending_id:
            return None
        for ending in owvn_content.endings:
            if ending["id"] == ending_id:
                return ending
        return None

    def owvn_has_item(item_id):
        return owvn_state.get("inventory", {}).get(item_id, 0) > 0

    def owvn_test_set_variable(name, value):
        owvn_variables[name] = value

    def owvn_after_load():
        expected = owvn_content.manifest["contentVersion"]
        if owvn_state.get("content_version") != expected:
            renpy.log("OWVN: save was created with content version %r; current pack is %r." % (owvn_state.get("content_version"), expected))
        try:
            save_schema = int(owvn_state.get("schema_version", 0) or 0)
        except (TypeError, ValueError):
            save_schema = 0
        changed = False
        if save_schema > OWVN_SAVE_SCHEMA:
            renpy.log(
                "OWVN: save schema %r is newer than this runtime (%r); loading conservatively without downgrading it."
                % (save_schema, OWVN_SAVE_SCHEMA)
            )
        elif save_schema < OWVN_SAVE_SCHEMA:
            owvn_state["schema_version"] = OWVN_SAVE_SCHEMA
            changed = True
        defaults = {
            "quests": {},
            "inventory": {},
            "relationships": {},
            "events": {},
            "choices": [],
            "last_line": None,
            "scene": None,
            "scene_step": None,
            "ending": None,
            "endings": [],
            "location": owvn_content.start_location,
            "clock": {
                "day": int((owvn_content.settings.get("clock") or {}).get("startDay", 1)),
                "weekday": _OWVN_WEEKDAYS.index(
                    (owvn_content.settings.get("clock") or {}).get("startWeekday", "monday")
                ),
                "minute": int((owvn_content.settings.get("clock") or {}).get("startMinute", 480)),
            },
            "money": int(owvn_content.settings.get("startingMoney", 0)),
            "encounters": {},
            "actions": {},
            "clues": {},
        }
        for key, value in defaults.items():
            if key not in owvn_state:
                owvn_state[key] = value
                changed = True
        clock = owvn_state.setdefault("clock", {})
        for key, value in defaults["clock"].items():
            if key not in clock:
                clock[key] = value
                changed = True
        if not owvn_state.get("location") and owvn_content.locations:
            owvn_state["location"] = owvn_content.locations[0]["id"]
            changed = True
        if _owvn_seed_clues():
            changed = True
        owvn_ensure_accessibility()
        if changed:
            renpy.block_rollback()

    def owvn_save_directory_ready():
        return bool(config.save_directory)

    config.overlay_screens.append("quick_menu")
    config.overlay_screens.append("owvn_hud")

label after_load:
    $ owvn_after_load()
    return
