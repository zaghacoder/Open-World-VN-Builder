# OWVN Stage 13: native actions, day cycle, and evidence.
#
# Actions are data-driven. Costs are preflighted before any state changes, and
# state is restored if an effect raises, so a failed action cannot leave the
# player poorer or half-way through a day.

init -50 python:
    import traceback

    def _owvn_action_definition(action_id):
        for action in owvn_content.actions:
            if action.get("id") == action_id:
                return action
        return None

    def _owvn_clue_definition(clue_id):
        for clue in owvn_content.clues:
            if clue.get("id") == clue_id:
                return clue
        return None

    def _owvn_variable_definition(variable_id):
        for variable in owvn_content.variables:
            if variable.get("id") == variable_id:
                return variable
        return None

    def _owvn_variable_name(variable_id):
        variable = _owvn_variable_definition(variable_id)
        return variable.get("name", variable_id) if variable else variable_id

    def _owvn_camel_field(field):
        parts = field.split("_")
        return parts[0] + "".join(part[:1].upper() + part[1:] for part in parts[1:])

    def _owvn_gameplay_line_id(record_kind, record_id, field):
        return "owvn_%s_%s_%s" % (record_kind, record_id, field)

    def owvn_action_text(action, field, default=""):
        value = action.get(_owvn_camel_field(field)) or default
        return owvn_t(_owvn_gameplay_line_id("action", action["id"], field), value)

    def owvn_clue(clue_id):
        return _owvn_clue_definition(clue_id)

    def owvn_clue_text(clue, field, default=""):
        value = clue.get(_owvn_camel_field(field)) or default
        return owvn_t(_owvn_gameplay_line_id("clue", clue["id"], field), value)

    def _owvn_number(value):
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    def _owvn_day_cycle():
        return owvn_content.settings.get("dayCycle") or {}

    def _owvn_day_cycle_enabled():
        return bool(_owvn_day_cycle().get("enabled"))

    def _owvn_copy_state(value):
        # RevertableDict/RevertableList are not guaranteed to survive copy,
        # so copy the plain JSON-shaped state explicitly.
        if hasattr(value, "items"):
            copied = {}
            for key, item in value.items():
                copied[key] = _owvn_copy_state(item)
            return copied
        if isinstance(value, (list, tuple)):
            return [_owvn_copy_state(item) for item in value]
        return value

    def _owvn_audio_snapshot():
        # Actions can include audio effects. Snapshot the tracks that can be
        # restored exactly; a one-shot sound is restarted if it was playing.
        try:
            tracks = {}
            for channel in ("music", "ambience"):
                playing = renpy.music.get_playing(channel=channel)
                loop = renpy.music.get_loop(channel=channel)
                tracks[channel] = (playing, tuple(loop or ()))
            tracks["sound"] = renpy.sound.get_playing()
            return tracks
        except Exception:
            return {}

    def _owvn_audio_restore(snapshot):
        if not snapshot:
            return
        try:
            for channel in ("music", "ambience"):
                wanted = snapshot.get(channel)
                playing = renpy.music.get_playing(channel=channel)
                loop = renpy.music.get_loop(channel=channel)
                current = (playing, tuple(loop or ()))
                if wanted == current:
                    continue
                wanted_track = wanted[0] if wanted else None
                if wanted_track:
                    renpy.music.play(
                        wanted_track,
                        channel=channel,
                        loop=True,
                        fadeout=0,
                        fadein=0,
                        if_changed=False,
                    )
                else:
                    renpy.music.stop(channel=channel)
            wanted_sound = snapshot.get("sound")
            current_sound = renpy.sound.get_playing()
            if (wanted_sound or None) != (current_sound or None):
                renpy.sound.stop()
                if wanted_sound:
                    renpy.sound.play(wanted_sound)
        except Exception:
            renpy.log("OWVN: could not restore audio after rollback.\n%s" % traceback.format_exc())

    def _owvn_snapshot():
        return (
            _owvn_copy_state(owvn_state),
            _owvn_copy_state(owvn_variables),
            _owvn_audio_snapshot(),
        )

    def _owvn_restore(snapshot):
        owvn_state.clear()
        owvn_state.update(snapshot[0])
        owvn_variables.clear()
        owvn_variables.update(snapshot[1])
        _owvn_audio_restore(snapshot[2])

    def _owvn_action_usage(action_id):
        usage = (owvn_state.get("actions") or {}).get(action_id)
        if not usage:
            return {"count": 0, "lastDay": None, "lastTotal": None}
        return usage

    def owvn_action_used(action_id):
        return int(_owvn_action_usage(action_id).get("count", 0))

    def _owvn_action_minutes(action):
        minutes = int((action.get("cost") or {}).get("minutes", 0))
        for effect in action.get("effects", []):
            if effect.get("type") == "advance_time":
                minutes += int(effect.get("minutes", 0) or 0)
        return minutes

    def _owvn_day_limit_reason(minutes):
        cycle = _owvn_day_cycle()
        if not cycle.get("enabled"):
            return None
        max_day = cycle.get("maxDay")
        if max_day is None:
            return None
        projected = owvn_clock_total() + max(0, int(minutes))
        if projected // 1440 + 1 > int(max_day):
            return "There are no more days."
        return None

    def _owvn_cooldown_reason(action):
        cooldown = int(action.get("cooldownMinutes", 0) or 0)
        if cooldown <= 0:
            return None
        last_total = _owvn_action_usage(action["id"]).get("lastTotal")
        if last_total is None:
            return None
        remaining = cooldown - (owvn_clock_total() - int(last_total))
        if remaining <= 0:
            return None
        return "Available again in %d min." % remaining

    def _owvn_action_cost_reason(action):
        cost = action.get("cost") or {}
        money = int(cost.get("money", 0) or 0)
        if money and owvn_money() < money:
            return "You need $%d." % money
        for entry in cost.get("variables", []):
            variable_id = entry.get("variable")
            amount = entry.get("amount", 0)
            current = owvn_variables.get(variable_id, 0)
            try:
                enough = current >= amount
            except TypeError:
                enough = False
            if not enough:
                return "You need %s more %s." % (
                    _owvn_number(amount),
                    _owvn_variable_name(variable_id),
                )
        for entry in cost.get("items", []):
            item_id = entry.get("item")
            quantity = int(entry.get("quantity", 1))
            if owvn_item_count(item_id) < quantity:
                item = _owvn_item_definition(item_id)
                name = item.get("name", item_id) if item else item_id
                return "You need %d %s." % (quantity, name)
        return None

    def owvn_action_reason(action_id):
        action = _owvn_action_definition(action_id)
        if action is None:
            return "This action is not available."
        if action.get("hidden"):
            return "This action is not available."
        locations = action.get("locations") or []
        if locations and owvn_state.get("location") not in locations:
            return owvn_action_text(
                action, "locked_text", "You are not in the right place."
            )
        if not owvn_conditions_met(action.get("conditions")):
            return owvn_action_text(action, "locked_text", "Not available right now.")
        usage = _owvn_action_usage(action_id)
        if action.get("once") and int(usage.get("count", 0)) >= 1:
            return "You have already done this."
        if action.get("oncePerDay"):
            last_day = usage.get("lastDay")
            if last_day is not None and int(_owvn_clock().get("day", 1)) <= int(last_day):
                return "You have already done this today."
        cooldown = _owvn_cooldown_reason(action)
        if cooldown:
            return cooldown
        cost_reason = _owvn_action_cost_reason(action)
        if cost_reason:
            return cost_reason
        return _owvn_day_limit_reason(_owvn_action_minutes(action))

    def owvn_action_available(action_id):
        return owvn_action_reason(action_id) is None

    def owvn_action(action_id):
        return _owvn_action_definition(action_id)

    def owvn_action_ids():
        return sorted(action["id"] for action in owvn_content.actions)

    def owvn_actions_here():
        here = owvn_state.get("location")
        actions = []
        for action in owvn_content.actions:
            if action.get("hidden"):
                continue
            locations = action.get("locations") or []
            if locations and here not in locations:
                continue
            actions.append(action)
        actions.sort(key=lambda item: (item.get("order", 0), item["id"]))
        return actions

    def owvn_action_groups():
        groups = {}
        order = []
        for action in owvn_actions_here():
            category = action.get("category") or "General"
            if category not in groups:
                groups[category] = []
                order.append(category)
            groups[category].append(action)
        return [{"name": name, "actions": groups[name]} for name in order]

    def owvn_action_cost_label(action):
        cost = action.get("cost") or {}
        parts = []
        minutes = int(cost.get("minutes", 0) or 0)
        if minutes:
            parts.append("%d min" % minutes)
        money = int(cost.get("money", 0) or 0)
        if money:
            parts.append("$%d" % money)
        for entry in cost.get("variables", []):
            parts.append("%s %s" % (
                _owvn_number(entry.get("amount", 0)),
                _owvn_variable_name(entry.get("variable")),
            ))
        for entry in cost.get("items", []):
            item_id = entry.get("item")
            item = _owvn_item_definition(item_id)
            name = item.get("name", item_id) if item else item_id
            parts.append("%d %s" % (int(entry.get("quantity", 1)), name))
        return "  ·  ".join(parts) if parts else "Free"

    def _owvn_action_dialogue_label(action):
        dialogue_id = action.get("dialogue")
        if not dialogue_id:
            return None
        for dialogue in owvn_content.dialogues:
            if dialogue.get("id") == dialogue_id:
                return "owvn_dlg_%s__%s" % (dialogue_id, dialogue.get("entry"))
        return None

    def _owvn_clue_names(clue_ids):
        names = []
        for clue_id in clue_ids:
            clue = _owvn_clue_definition(clue_id)
            names.append(owvn_clue_text(clue, "name", clue_id) if clue else clue_id)
        return names

    def owvn_do_action(action_id):
        global _OWVN_TEST_FAIL_ACTION, _OWVN_TEST_FAIL_AFTER_ACTION
        reason = owvn_action_reason(action_id)
        action = _owvn_action_definition(action_id)
        if reason or action is None:
            return {
                "ok": False,
                "actionId": action_id,
                "reason": reason or "This action is not available.",
            }
        snapshot = _owvn_snapshot()
        start_day = int(_owvn_clock().get("day", 1))
        before_clues = set((owvn_state.get("clues") or {}).keys())
        try:
            cost = action.get("cost") or {}
            minutes = int(cost.get("minutes", 0) or 0)
            money = int(cost.get("money", 0) or 0)
            if money and not owvn_spend_money(money):
                raise Exception("action money cost could not be paid")
            for entry in cost.get("variables", []):
                variable_id = entry.get("variable")
                owvn_variables[variable_id] = owvn_variables.get(variable_id, 0) - entry.get("amount", 0)
            for entry in cost.get("items", []):
                owvn_remove_item(entry.get("item"), int(entry.get("quantity", 1)))
            if _OWVN_TEST_FAIL_ACTION == action_id:
                _OWVN_TEST_FAIL_ACTION = None
                raise Exception("injected action failure")
            # The action's own duration elapses before its outcome effects run,
            # so "discovered at" timestamps and effects see the completion time.
            if minutes:
                owvn_advance_minutes(minutes)
            for effect in action.get("effects", []):
                owvn_apply_effect(effect)
            if _OWVN_TEST_FAIL_AFTER_ACTION == action_id:
                _OWVN_TEST_FAIL_AFTER_ACTION = None
                raise Exception("injected post-effect failure")
            usage = owvn_state.setdefault("actions", {}).setdefault(action_id, {})
            usage["count"] = int(usage.get("count", 0)) + 1
            usage["lastDay"] = start_day
            usage["lastTotal"] = owvn_clock_total()
            after_clues = set((owvn_state.get("clues") or {}).keys())
            new_clues = _owvn_clue_names(sorted(after_clues - before_clues))
            return {
                "ok": True,
                "actionId": action_id,
                "actionName": owvn_action_text(action, "name", action_id),
                "text": owvn_action_text(action, "result_text"),
                "cost": owvn_action_cost_label(action),
                "day": int(_owvn_clock().get("day", 1)),
                "minute": int(_owvn_clock().get("minute", 0)),
                "newClues": new_clues,
                "dialogue": _owvn_action_dialogue_label(action),
            }
        except Exception:
            _owvn_restore(snapshot)
            renpy.log("OWVN: action %r failed and was rolled back.\n%s" % (action_id, traceback.format_exc()))
            return {
                "ok": False,
                "actionId": action_id,
                "reason": "That action could not be completed.",
            }

    _OWVN_TEST_FAIL_ACTION = None
    _OWVN_TEST_FAIL_AFTER_ACTION = None

    def owvn_test_fail_next_action(action_id):
        # Developer-only hook used by generated regression suites to prove that
        # a mid-action failure rolls back every cost and effect.
        global _OWVN_TEST_FAIL_ACTION
        _OWVN_TEST_FAIL_ACTION = action_id

    def owvn_test_fail_after_next_action(action_id):
        # Failure after effects proves audio and clues are restored too.
        global _OWVN_TEST_FAIL_AFTER_ACTION
        _OWVN_TEST_FAIL_AFTER_ACTION = action_id

    def owvn_test_action(action_id):
        return owvn_do_action(action_id)

    def _owvn_sleep_minutes():
        cycle = _owvn_day_cycle()
        wake = int(cycle.get("wakeMinute", 420))
        minute = int(_owvn_clock().get("minute", 0))
        if minute < wake:
            return wake - minute
        return (1440 - minute) + wake

    def owvn_sleep_reason():
        cycle = _owvn_day_cycle()
        if not cycle.get("enabled"):
            return "The day cycle is disabled."
        if cycle.get("conditions") and not owvn_conditions_met(cycle.get("conditions")):
            return "You cannot rest yet."
        return _owvn_day_limit_reason(_owvn_sleep_minutes())

    def owvn_can_sleep():
        return owvn_sleep_reason() is None

    def owvn_sleep():
        reason = owvn_sleep_reason()
        if reason:
            return {"ok": False, "actionName": "Sleep", "reason": reason}
        snapshot = _owvn_snapshot()
        before_clues = set((owvn_state.get("clues") or {}).keys())
        try:
            owvn_advance_minutes(_owvn_sleep_minutes())
            for effect in _owvn_day_cycle().get("sleepEffects", []):
                owvn_apply_effect(effect)
            after_clues = set((owvn_state.get("clues") or {}).keys())
            new_clues = _owvn_clue_names(sorted(after_clues - before_clues))
            return {
                "ok": True,
                "actionId": "__sleep__",
                "actionName": "Sleep",
                "text": "You wake on Day %d at %02d:%02d." % (
                    int(_owvn_clock().get("day", 1)),
                    int(_owvn_clock().get("minute", 0)) // 60,
                    int(_owvn_clock().get("minute", 0)) % 60,
                ),
                "cost": "",
                "day": int(_owvn_clock().get("day", 1)),
                "minute": int(_owvn_clock().get("minute", 0)),
                "newClues": new_clues,
                "dialogue": None,
            }
        except Exception:
            _owvn_restore(snapshot)
            renpy.log("OWVN: sleep failed and was rolled back.\n%s" % traceback.format_exc())
            return {"ok": False, "actionName": "Sleep", "reason": "You could not rest."}

    def owvn_test_sleep():
        return owvn_sleep()

    def _owvn_daily_tick():
        cycle = _owvn_day_cycle()
        if not cycle.get("enabled"):
            return
        for effect in cycle.get("dailyEffects", []):
            # A daily effect is all-or-nothing. A failing effect must not leave
            # a half-applied reward or penalty behind for the new day.
            snapshot = _owvn_snapshot()
            try:
                owvn_apply_effect(effect)
            except Exception:
                _owvn_restore(snapshot)
                renpy.log("OWVN: daily effect failed and was rolled back.\n%s" % traceback.format_exc())

    def _owvn_clue_state(clue_id):
        value = (owvn_state.get("clues") or {}).get(clue_id)
        if hasattr(value, "get"):
            return value
        if value:
            return {"found": True}
        return {}

    def owvn_has_clue(clue_id):
        return bool(_owvn_clue_state(clue_id).get("found"))

    def owvn_clue_found_at(clue_id):
        state = _owvn_clue_state(clue_id)
        if not state.get("found"):
            return None
        return state

    def owvn_discover_clue(clue_id):
        clue = _owvn_clue_definition(clue_id)
        if clue is None:
            renpy.log("OWVN: tried to discover unknown clue %r" % (clue_id,))
            return False
        if owvn_has_clue(clue_id):
            return False
        owvn_state.setdefault("clues", {})[clue_id] = {
            "found": True,
            "day": int(_owvn_clock().get("day", 1)),
            "minute": int(_owvn_clock().get("minute", 0)),
        }
        return True

    def _owvn_seed_clues():
        changed = False
        clues = owvn_state.setdefault("clues", {})
        for clue in owvn_content.clues:
            if clue.get("initial") and not owvn_has_clue(clue["id"]):
                clues[clue["id"]] = {
                    "found": True,
                    "day": int(_owvn_clock().get("day", 1)),
                    "minute": int(_owvn_clock().get("minute", 0)),
                }
                changed = True
        return changed

    def owvn_clue_count():
        return sum(1 for clue in owvn_content.clues if owvn_has_clue(clue["id"]))

    def owvn_evidence_groups():
        groups = {}
        order = []
        clues = [clue for clue in owvn_content.clues if owvn_has_clue(clue["id"])]
        clues.sort(key=lambda item: (item.get("order", 0), item["id"]))
        for clue in clues:
            if clue.get("hidden") and not owvn_has_clue(clue["id"]):
                continue
            category = clue.get("category") or "Evidence"
            if category not in groups:
                groups[category] = []
                order.append(category)
            groups[category].append(clue)
        return [{"name": name, "clues": groups[name]} for name in order]

    def owvn_action_hub_available():
        return bool(owvn_content.actions) or _owvn_day_cycle_enabled()

    def owvn_open_actions():
        renpy.call_in_new_context("owvn_action_hub")

screen owvn_actions():
    modal True
    zorder 160
    add Solid(owvn_rgba("background", "f2"))
    $ hub_width = min(1180, max(620, config.screen_width - 80))
    $ hub_height = min(480, max(140, config.screen_height - 270))
    $ scroll_width = max(320, hub_width - 90)
    frame:
        xalign 0.5
        yalign 0.5
        xsize hub_width
        padding (34, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 12
            text "Actions" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            text (owvn_clock_label() + "  ·  " + owvn_location_name()) size owvn_text_size(18) color owvn_color("muted")
            $ groups = owvn_action_groups()
            if not groups:
                text "Nothing to do here right now." size owvn_text_size(22) color owvn_color("muted")
            hbox:
                spacing 8
                viewport:
                    id "owvn_action_scroll"
                    xsize scroll_width
                    ysize hub_height
                    mousewheel True
                    vbox:
                        spacing 10
                        for group in groups:
                            text group["name"] size owvn_text_size(22) color owvn_color("accent")
                            for action in group["actions"]:
                                $ reason = owvn_action_reason(action["id"])
                                $ action_name = owvn_action_text(action, "name", action["id"])
                                $ action_description = owvn_action_text(action, "description")
                                frame:
                                    background Solid(owvn_color("surfaceAlt"))
                                    padding (18, 10)
                                    xfill True
                                    vbox:
                                        spacing 3
                                        textbutton (action_name + "  ·  " + owvn_action_cost_label(action)) action Return(action["id"]) sensitive (reason is None) text_size owvn_text_size(22) text_color (owvn_color("text") if reason is None else owvn_color("muted"))
                                        if action_description:
                                            text action_description size owvn_text_size(17) color owvn_color("muted")
                                        if reason is not None:
                                            text reason size owvn_text_size(16) color owvn_color("danger")
                vbar:
                    value YScrollValue("owvn_action_scroll")
                    xsize 10
                    ysize hub_height
            if _owvn_day_cycle_enabled():
                $ sleep_reason = owvn_sleep_reason()
                hbox:
                    spacing 14
                    textbutton "Sleep until wake time" action Return("__sleep__") sensitive (sleep_reason is None) text_size owvn_text_size(18)
                    if sleep_reason:
                        text sleep_reason size owvn_text_size(16) color owvn_color("muted") yalign 0.5
            hbox:
                spacing 16
                textbutton "Close" action Return("__close__") text_size owvn_text_size(18)

screen owvn_action_result(result):
    modal True
    zorder 170
    add Solid(owvn_rgba("background", "f2"))
    frame:
        xalign 0.5
        yalign 0.5
        xsize min(820, max(520, config.screen_width - 80))
        padding (34, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 14
            text result.get("actionName", "Action") size owvn_text_size(36) color owvn_color("accent") font owvn_font
            if result.get("cost"):
                text ("Cost: " + result["cost"]) size owvn_text_size(17) color owvn_color("muted")
            if result.get("text"):
                text result["text"] size owvn_text_size(22) color owvn_color("text")
            text ("Day " + str(result.get("day", 1)) + "  ·  " + "%02d:%02d" % (int(result.get("minute", 0)) // 60, int(result.get("minute", 0)) % 60)) size owvn_text_size(17) color owvn_color("muted")
            for name in result.get("newClues", []):
                text ("New evidence: " + name) size owvn_text_size(19) color owvn_color("success")
            textbutton "Continue" action Return() text_size owvn_text_size(18)

screen owvn_action_notice(message):
    modal True
    zorder 170
    add Solid(owvn_rgba("background", "f2"))
    frame:
        xalign 0.5
        yalign 0.5
        xsize min(720, max(480, config.screen_width - 80))
        padding (34, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 14
            text "Action unavailable" size owvn_text_size(34) color owvn_color("danger") font owvn_font
            text message size owvn_text_size(21) color owvn_color("text")
            textbutton "Continue" action Return() text_size owvn_text_size(18)

screen owvn_evidence():
    modal True
    zorder 150
    add Solid(owvn_rgba("background", "ee"))
    $ evidence_width = min(960, max(560, config.screen_width - 80))
    $ evidence_height = min(500, max(140, config.screen_height - 220))
    $ evidence_scroll_width = max(280, evidence_width - 82)
    frame:
        xalign 0.5
        yalign 0.5
        xsize evidence_width
        padding (32, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 14
            text "Evidence" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            text (str(owvn_clue_count()) + " of " + str(len(owvn_content.clues)) + " clues found") size owvn_text_size(18) color owvn_color("muted")
            $ groups = owvn_evidence_groups()
            if not groups:
                text "No evidence yet. Actions and conversations can uncover clues." size owvn_text_size(20) color owvn_color("muted")
            hbox:
                spacing 8
                viewport:
                    id "owvn_evidence_scroll"
                    xsize evidence_scroll_width
                    ysize evidence_height
                    mousewheel True
                    vbox:
                        spacing 14
                        for group in groups:
                            text group["name"] size owvn_text_size(22) color owvn_color("accent")
                            for clue in group["clues"]:
                                $ found_at = owvn_clue_found_at(clue["id"]) or {}
                                $ clue_name = owvn_clue_text(clue, "name", clue["id"])
                                $ clue_description = owvn_clue_text(clue, "description")
                                text clue_name size owvn_text_size(25) color owvn_color("text")
                                if clue_description:
                                    text clue_description size owvn_text_size(18) color owvn_color("muted")
                                if found_at.get("day") is not None:
                                    text ("Found Day " + str(found_at.get("day")) + " at " + "%02d:%02d" % (int(found_at.get("minute", 0)) // 60, int(found_at.get("minute", 0)) % 60)) size owvn_text_size(16) color owvn_color("success")
                vbar:
                    value YScrollValue("owvn_evidence_scroll")
                    xsize 10
                    ysize evidence_height
            textbutton "Close" action Hide("owvn_evidence") text_size owvn_text_size(18)

label owvn_action_hub:
    while True:
        call screen owvn_actions
        $ owvn_action_choice = _return
        if owvn_action_choice == "__close__":
            return
        if owvn_action_choice == "__sleep__":
            $ owvn_action_outcome = owvn_sleep()
        else:
            $ owvn_action_outcome = owvn_do_action(owvn_action_choice)
        if owvn_action_outcome.get("ok"):
            call screen owvn_action_result(result=owvn_action_outcome)
            if owvn_action_outcome.get("dialogue"):
                call expression owvn_action_outcome["dialogue"]
        else:
            call screen owvn_action_notice(message=owvn_action_outcome.get("reason") or "That action could not be completed.")
    return
