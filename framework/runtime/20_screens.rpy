screen say(who, what):
    window:
        id "window"
        background Solid(owvn_rgba("surface", "e6"))
        padding (60, 28)
        vbox:
            spacing 8
            if who is not None:
                text who id "who" size owvn_text_size(32) color owvn_color("accent") font owvn_font
            text what id "what" size owvn_text_size(28) color owvn_color("text") font owvn_font

style choice_vbox is vbox
style choice_button is button
style choice_button_text is button_text
style choice_vbox:
    xalign 0.5
    yalign 0.55
    spacing 12
style choice_button:
    xsize 460
    padding (24, 12)
style choice_button_text:
    xalign 0.5
    size 26

screen choice(items):
    style_prefix "choice"
    vbox:
        for item in items:
            textbutton item.caption action item.action text_size owvn_text_size(26) text_font owvn_font

screen quick_menu():
    zorder 100
    if quick_menu and not renpy.get_screen("main_menu"):
        hbox:
            xalign 0.5
            yalign 0.98
            spacing 10
            if owvn_action_hub_available():
                textbutton "Actions" action Function(owvn_open_actions) text_size owvn_text_size(17)
            textbutton "Map" action Call("owvn_world_map") text_size owvn_text_size(17)
            textbutton "Journal" action Show("owvn_journal") text_size owvn_text_size(17)
            if owvn_content.clues:
                textbutton "Evidence" action Show("owvn_evidence") text_size owvn_text_size(17)
            textbutton "Bag" action Show("owvn_inventory") text_size owvn_text_size(17)
            textbutton "Bonds" action Show("owvn_bonds") text_size owvn_text_size(17)
            textbutton "History" action ShowMenu("history") text_size owvn_text_size(17)
            textbutton "Endings" action Show("owvn_endings") text_size owvn_text_size(17)
            textbutton "Save" action ShowMenu("save") text_size owvn_text_size(17)
            textbutton "Load" action ShowMenu("load") text_size owvn_text_size(17)
            textbutton "Access" action Show("owvn_accessibility") text_size owvn_text_size(17)
            textbutton "Prefs" action ShowMenu("preferences") text_size owvn_text_size(17)
            textbutton "Menu" action MainMenu() text_size owvn_text_size(17)

screen owvn_hud():
    zorder 90
    if quick_menu and not renpy.get_screen("main_menu"):
        frame:
            xalign 0.99
            yalign 0.015
            padding (18, 10)
            background Solid(owvn_rgba("surface", "cc"))
            vbox:
                spacing 4
                text owvn_clock_label() size owvn_text_size(18) color owvn_color("accent") font owvn_font
                text (owvn_location_name() + "  ·  $" + str(owvn_money())) size owvn_text_size(18) color owvn_color("muted") font owvn_font

screen owvn_journal():
    modal True
    zorder 150
    add Solid(owvn_rgba("background", "ee"))
    frame:
        xalign 0.5
        yalign 0.5
        xsize 900
        padding (32, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 14
            text "Journal" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            $ counts = owvn_quest_counts()
            text (str(counts.get("active", 0)) + " active  ·  " + str(counts.get("complete", 0)) + " complete  ·  " + str(counts.get("failed", 0)) + " failed") size owvn_text_size(18) color owvn_color("muted")
            viewport:
                ysize 560
                scrollbars "vertical"
                mousewheel True
                vbox:
                    spacing 14
                    for status, heading in (("active", "Active"), ("complete", "Completed"), ("failed", "Failed")):
                        $ group = [quest for quest in owvn_content.quests if owvn_quest_status(quest["id"]) == status]
                        if group:
                            text heading size owvn_text_size(22) color owvn_color("accent")
                            for quest in group:
                                $ stage = next((item for item in quest["stages"] if item["id"] == owvn_quest_stage(quest["id"])), None)
                                text quest["name"] size owvn_text_size(26) color owvn_color("text")
                                text (stage["name"] if stage else "Not started") size owvn_text_size(20) color owvn_color("muted")
                                if stage and stage.get("description"):
                                    text stage["description"] size owvn_text_size(18) color owvn_color("muted")
            textbutton "Close" action Hide("owvn_journal") text_size owvn_text_size(18)

screen owvn_inventory():
    modal True
    zorder 150
    add Solid(owvn_rgba("background", "ee"))
    frame:
        xalign 0.5
        yalign 0.5
        padding (32, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 14
            text "Bag" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            text ("$" + str(owvn_money()) + "  ·  carried value $" + str(owvn_inventory_value())) size owvn_text_size(20) color owvn_color("accent")
            $ held = owvn_state.get("inventory", {})
            if not held:
                text "Nothing yet." size owvn_text_size(20) color owvn_color("muted")
            viewport:
                ysize 440
                scrollbars "vertical"
                mousewheel True
                vbox:
                    spacing 12
                    for item in owvn_content.items:
                        $ quantity = held.get(item["id"], 0)
                        if quantity:
                            text (item["name"] + " x" + str(quantity)) size owvn_text_size(22) color owvn_color("text")
                            text (item.get("itemType", "item") + "  ·  $" + str(item.get("value", 0)) + " each") size owvn_text_size(16) color owvn_color("muted")
                            text item["description"] size owvn_text_size(18) color owvn_color("muted")
            textbutton "Close" action Hide("owvn_inventory") text_size owvn_text_size(18)

screen owvn_bonds():
    modal True
    zorder 150
    add Solid(owvn_rgba("background", "ee"))
    frame:
        xalign 0.5
        yalign 0.5
        padding (32, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 14
            text "Bonds" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            for relationship in owvn_content.relationships:
                $ value = owvn_relationship(relationship["character"], relationship["dimension"])
                $ bond_label = owvn_character_name(relationship["character"]) + " / " + relationship["dimension"]
                $ schedule = owvn_npc_schedule(relationship["character"])
                text (bond_label + ": " + str(value) + "  (" + str(relationship["minimum"]) + " to " + str(relationship["maximum"]) + ")") size owvn_text_size(22) color owvn_color("text")
                text relationship["description"] size owvn_text_size(17) color owvn_color("muted")
                if schedule:
                    text ("Now: " + schedule.get("activity", schedule["location"])) size owvn_text_size(16) color owvn_color("muted")
            textbutton "Close" action Hide("owvn_bonds") text_size owvn_text_size(18)

screen owvn_map():
    modal True
    zorder 155
    add Solid(owvn_rgba("background", "ee"))
    frame:
        xalign 0.5
        yalign 0.5
        padding (28, 24)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 12
            hbox:
                spacing 24
                text "Travel" size owvn_text_size(40) color owvn_color("accent") font owvn_font
                text owvn_clock_label() size owvn_text_size(20) color owvn_color("muted") yalign 0.6
            text ("You are at " + owvn_location_name() + ". Choose a connected location.") size owvn_text_size(18) color owvn_color("muted")
            fixed:
                xysize (1080, 500)
                add Solid(owvn_color("background"))
                for index, location in enumerate(owvn_content.locations):
                    $ mx = 40 + int((location.get("mapX") if location.get("mapX") is not None else (index % 4) * 250 + 90) * 0.9)
                    $ my = 40 + int((location.get("mapY") if location.get("mapY") is not None else (index // 4) * 170 + 70) * 0.42)
                    $ is_current = location["id"] == owvn_location()
                    $ reachable = owvn_can_travel(location["id"])
                    button:
                        xpos mx
                        ypos my
                        xanchor 0.5
                        yanchor 0.5
                        xsize 210
                        padding (16, 10)
                        sensitive reachable
                        action Return(location["id"])
                        background Solid(owvn_color("surfaceAlt"))
                        hover_background Solid(owvn_color("surfaceHover"))
                        vbox:
                            spacing 3
                            text location["name"] size owvn_text_size(19) color (owvn_color("accent") if is_current else owvn_color("text"))
                            if location.get("region"):
                                text location["region"] size owvn_text_size(14) color owvn_color("muted")
                            if is_current:
                                text "current location" size owvn_text_size(14) color owvn_color("accent")
                            elif reachable:
                                text (str(location.get("travelMinutes", 0)) + " min travel") size owvn_text_size(14) color owvn_color("success")
                            else:
                                text "no route" size owvn_text_size(14) color owvn_color("muted")
            $ present = [owvn_character_name(item) for item in owvn_npcs_at(owvn_location())]
            if present:
                text ("Present: " + ", ".join(present)) size owvn_text_size(18) color owvn_color("muted")
            text "Travel advances the world clock. Encounters run on arrival." size owvn_text_size(16) color owvn_color("muted")
            hbox:
                spacing 16
                textbutton "Close" action Return("__close__") text_size owvn_text_size(18)

screen history():
    tag menu
    modal True
    add Solid(owvn_color("background"))
    frame:
        xalign 0.5
        yalign 0.5
        xsize 1100
        ysize 720
        padding (32, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 14
            text "History" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            viewport:
                ysize 540
                scrollbars "vertical"
                mousewheel True
                vbox:
                    spacing 10
                    $ entries = _history_list or []
                    if not entries:
                        text "Nothing has been said yet." size owvn_text_size(20) color owvn_color("muted")
                    for entry in entries:
                        if entry.who:
                            text entry.who size owvn_text_size(20) color owvn_color("accent")
                        text entry.what size owvn_text_size(22) color owvn_color("text")
            textbutton "Back" action Return() text_size owvn_text_size(18)

screen owvn_endings():
    modal True
    zorder 160
    add Solid(owvn_rgba("background", "ee"))
    frame:
        xalign 0.5
        yalign 0.5
        xsize 900
        padding (32, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 14
            text "Endings" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            $ unlocked = owvn_unlocked_endings()
            if not owvn_content.endings:
                text "No endings are authored yet." size owvn_text_size(20) color owvn_color("muted")
            for ending in owvn_content.endings:
                if ending.get("hidden") and ending["id"] not in unlocked:
                    text "???" size owvn_text_size(24) color owvn_color("muted")
                elif ending["id"] in unlocked:
                    text ending["name"] size owvn_text_size(24) color owvn_color("accent")
                    text ending["description"] size owvn_text_size(18) color owvn_color("muted")
                    if ending.get("epilogue"):
                        text ending["epilogue"] size owvn_text_size(18) color owvn_color("muted")
                else:
                    text "Locked" size owvn_text_size(20) color owvn_color("muted")
            textbutton "Close" action Hide("owvn_endings") text_size owvn_text_size(18)

screen owvn_ending():
    modal True
    zorder 170
    add Solid(owvn_color("background"))
    $ ending = owvn_current_ending()
    frame:
        xalign 0.5
        yalign 0.5
        xsize 900
        padding (40, 34)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 18
            text "ENDING" size owvn_text_size(20) color owvn_color("muted")
            text (ending["name"] if ending else "The end") size owvn_text_size(48) color owvn_color("accent") font owvn_font
            text (ending["epilogue"] if ending and ending.get("epilogue") else "") size owvn_text_size(24) color owvn_color("text")
            text "Unlocked in the gallery." size owvn_text_size(18) color owvn_color("muted")
            textbutton "Return" action Return() text_size owvn_text_size(18)

screen owvn_accessibility():
    modal True
    zorder 180
    add Solid(owvn_rgba("background", "f2"))
    frame:
        xalign 0.5
        yalign 0.5
        xsize 820
        padding (36, 30)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 16
            $ access = _owvn_theme().get("accessibility") or {}
            text "Accessibility" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            text ("Text scale: " + str(int(round(owvn_text_scale() * 100))) + "%") size owvn_text_size(22) color owvn_color("text")
            hbox:
                spacing 12
                textbutton "Smaller" action Function(owvn_text_scale_set, max(0.8, owvn_text_scale() - 0.1)) text_size owvn_text_size(18)
                textbutton "Default" action Function(owvn_text_scale_set, (_owvn_theme().get("typography") or {}).get("defaultScale", 1.0)) text_size owvn_text_size(18)
                textbutton "Larger" action Function(owvn_text_scale_set, owvn_text_scale() + 0.1) text_size owvn_text_size(18)
            if access.get("allowHighContrast", True):
                textbutton ("High contrast: ON" if owvn_high_contrast() else "High contrast: OFF"):
                    action Function(owvn_high_contrast_set, not owvn_high_contrast())
                    text_size owvn_text_size(20)
            if access.get("allowReducedMotion", True):
                textbutton ("Reduced motion: ON" if owvn_reduced_motion() else "Reduced motion: OFF"):
                    action Function(owvn_reduced_motion_set, not owvn_reduced_motion())
                    text_size owvn_text_size(20)
            $ notes = (_owvn_theme().get("accessibility") or {}).get("contentNotes", "")
            if notes:
                text "Content notes" size owvn_text_size(22) color owvn_color("accent")
                text notes size owvn_text_size(18) color owvn_color("muted")
            text "Reduced motion disables scene transitions. High contrast uses a high-visibility palette." size owvn_text_size(16) color owvn_color("muted")
            textbutton "Close" action Hide("owvn_accessibility") text_size owvn_text_size(18)

screen main_menu():
    tag menu
    add "owvn_menu_background" at owvn_fullscreen
    add Solid(owvn_rgba("background", "66"))
    frame:
        xalign 0.5
        yalign 0.5
        padding (48, 40)
        background Solid(owvn_rgba("surface", "e6"))
        vbox:
            spacing 18
            text config.name size owvn_text_size(56) color owvn_color("accent") font owvn_font
            text "A story shaped by your choices." size owvn_text_size(22) color owvn_color("muted")
            null height 16
            textbutton "Start" action Start() text_size owvn_text_size(24)
            textbutton "Load" action ShowMenu("load") text_size owvn_text_size(24)
            textbutton "Endings" action Show("owvn_endings") text_size owvn_text_size(24)
            textbutton "Accessibility" action Show("owvn_accessibility") text_size owvn_text_size(24)
            textbutton "Preferences" action ShowMenu("preferences") text_size owvn_text_size(24)
            textbutton "Quit" action Quit(confirm=True) text_size owvn_text_size(24)

screen file_slots(title):
    add Solid(owvn_color("background"))
    frame:
        xalign 0.5
        yalign 0.5
        padding (32, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 18
            text title size owvn_text_size(40) color owvn_color("accent") font owvn_font
            grid 3 2:
                spacing 12
                for slot in range(1, 7):
                    button:
                        xsize 250
                        ysize 110
                        action FileAction(slot)
                        background Solid(owvn_color("surfaceAlt"))
                        hover_background Solid(owvn_color("surfaceHover"))
                        vbox:
                            spacing 6
                            text "Slot [slot]" size owvn_text_size(24) color owvn_color("text")
                            text FileTime(slot, format="%Y-%m-%d %H:%M", empty="Empty") size owvn_text_size(16) color owvn_color("muted")
            textbutton "Back" action Return() text_size owvn_text_size(18)

screen save():
    tag menu
    use file_slots("Save")

screen load():
    tag menu
    use file_slots("Load")

screen preferences():
    tag menu
    add Solid(owvn_color("background"))
    frame:
        xalign 0.5
        yalign 0.5
        padding (32, 28)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 16
            text "Preferences" size owvn_text_size(40) color owvn_color("accent") font owvn_font
            hbox:
                spacing 12
                text "Text speed" size owvn_text_size(22) color owvn_color("text")
                bar value Preference("text speed") xsize 320
            hbox:
                spacing 12
                text "Auto-forward" size owvn_text_size(22) color owvn_color("text")
                bar value Preference("auto-forward time") xsize 320
            hbox:
                spacing 12
                text "Music volume" size owvn_text_size(22) color owvn_color("text")
                bar value Preference("music volume") xsize 320
            hbox:
                spacing 12
                text "Sound volume" size owvn_text_size(22) color owvn_color("text")
                bar value Preference("sound volume") xsize 320
            hbox:
                spacing 12
                textbutton "Window" action Preference("display", "window") text_size owvn_text_size(18)
                textbutton "Fullscreen" action Preference("display", "fullscreen") text_size owvn_text_size(18)
            if owvn_languages():
                hbox:
                    spacing 10
                    text "Language" size owvn_text_size(22) color owvn_color("text")
                    textbutton "Original" action Function(owvn_set_language, None) selected not owvn_language() text_size owvn_text_size(18)
                    for language in owvn_languages():
                        textbutton owvn_language_name(language) action Function(owvn_set_language, language) selected owvn_language() == language text_size owvn_text_size(18)
            textbutton "Accessibility and content notes" action Show("owvn_accessibility") text_size owvn_text_size(18)
            textbutton "Back" action Return() text_size owvn_text_size(18)

screen confirm(message, yes_action, no_action):
    modal True
    zorder 200
    add Solid("#000000cc")
    frame:
        xalign 0.5
        yalign 0.5
        padding (32, 24)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 18
            text message size owvn_text_size(24) color owvn_color("text")
            hbox:
                spacing 16
                textbutton "Yes" action yes_action text_size owvn_text_size(18)
                textbutton "No" action no_action text_size owvn_text_size(18)

screen notify(message):
    zorder 300
    frame:
        xalign 0.5
        yalign 0.05
        padding (18, 10)
        background Solid(owvn_color("surface"))
        text message size owvn_text_size(20) color owvn_color("text")
    timer 3.0 action Hide("notify")

screen input(prompt):
    modal True
    zorder 200
    frame:
        xalign 0.5
        yalign 0.5
        padding (32, 24)
        background Solid(owvn_color("surface"))
        vbox:
            spacing 12
            text prompt size owvn_text_size(24) color owvn_color("text")
            input id "input"

