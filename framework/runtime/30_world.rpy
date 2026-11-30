# Stage 4 world travel. The map returns a destination id or None for Close.

label owvn_world_map:
    while True:
        call screen owvn_map
        $ owvn_destination = _return
        if not owvn_destination or owvn_destination == "__close__":
            return
        if not owvn_can_travel(owvn_destination):
            $ renpy.notify("There is no route to that location.")
        else:
            $ owvn_travel(owvn_destination)
            $ owvn_dispatch_events("travel")
            $ owvn_encounter = owvn_pick_encounter()
            if owvn_encounter:
                $ owvn_mark_encounter(owvn_encounter["id"])
                call expression "owvn_encounter_" + owvn_encounter["id"]
    return
