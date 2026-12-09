"""Scene direction: who is on screen, which camera, which light, which gesture, how a scene begins.

Direction is data. A scene may say nothing (the planner directs it with sensible, varied
defaults), name a few things (a lighting preset, a camera for one line), or spell out every shot.
Everything named is checked against the presets below; nothing unknown is silently ignored.

This module plans and validates; it does not render. The clay renderer (sastudio.stopmotion and the
engine in engine/clay) films the plan. `sastudio direct` prints it, so a plan can be read and
corrected before anything is rendered.
"""

from __future__ import annotations

import difflib
import hashlib
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- presets
# Shots: lens in mm (35 mm equivalent), what the frame holds, how many characters it needs.
SHOTS: dict[str, dict] = {
    "establishing": {"lens": 24, "framing": "the whole set", "min": 0, "max": 6, "fstop": 8.0},
    "wide": {"lens": 28, "framing": "full figures", "min": 1, "max": 6, "fstop": 5.6},
    "medium": {"lens": 40, "framing": "waist up", "min": 1, "max": 1, "fstop": 4.0},
    "two_shot": {"lens": 35, "framing": "two figures, waist up", "min": 2, "max": 2, "fstop": 4.0},
    "over_shoulder": {"lens": 50, "framing": "the speaker past the listener's shoulder", "min": 2, "max": 2,
                      "fstop": 2.8},
    "close_up": {"lens": 65, "framing": "head and shoulders", "min": 1, "max": 1, "fstop": 2.8},
    "extreme_close_up": {"lens": 100, "framing": "eyes and mouth", "min": 1, "max": 1, "fstop": 2.0},
    "reaction": {"lens": 65, "framing": "a listener's face while someone else speaks", "min": 1, "max": 1,
                 "fstop": 2.8},
    "insert": {"lens": 85, "framing": "a prop: a phone screen, a laptop, a badge", "min": 0, "max": 0, "fstop": 2.8},
}
MOVES: dict[str, str] = {
    "static": "the camera holds still",
    "push_in": "a slow move closer, for a line that matters",
    "pull_out": "a slow move back, to end a moment",
    "pan": "the camera turns to follow someone",
    "tilt": "the camera tilts up or down",
    "track": "the camera travels alongside someone walking",
    "orbit": "a small arc around the subject",
}
HEIGHTS = ("eye", "low", "high")
# Lighting: colour temperature of the key light, fill and rim as a share of the key, exposure in
# stops, shadow softness 0 (hard) to 1 (soft), and whether lamps in the set are lit.
LIGHTING: dict[str, dict] = {
    "warm_interior": {"key_k": 3200, "fill": 0.45, "rim": 0.30, "exposure": 0.0, "softness": 0.65, "practicals": True},
    "soft_studio": {"key_k": 5000, "fill": 0.70, "rim": 0.20, "exposure": 0.2, "softness": 0.90, "practicals": False},
    "daylight": {"key_k": 5600, "fill": 0.50, "rim": 0.25, "exposure": 0.1, "softness": 0.50, "practicals": False},
    "office": {"key_k": 4500, "fill": 0.60, "rim": 0.15, "exposure": 0.0, "softness": 0.80, "practicals": False},
    "night_practical": {"key_k": 2700, "fill": 0.15, "rim": 0.50, "exposure": -0.7, "softness": 0.40,
                        "practicals": True},
    "dramatic": {"key_k": 4300, "fill": 0.10, "rim": 0.60, "exposure": -0.2, "softness": 0.25, "practicals": False},
    "suspense": {"key_k": 3800, "fill": 0.20, "rim": 0.45, "exposure": -0.4, "softness": 0.35, "practicals": True},
}
# A scene can tune its light on top of the preset (`direction.light`): the YAML name, the engine's name, and the range.
LIGHT_KNOBS: dict[str, tuple[str, float, float]] = {
    "temperature": ("key_k", 1800, 9000),          # the key's colour, in kelvin
    "key_direction": ("key_azimuth", -180, 180),   # degrees: 0 from behind the camera, 90 from camera right, 180 from behind the set
    "key_height": ("key_height", 5, 85),           # degrees above the horizon
    "key_strength": ("key_strength", 0.1, 4),      # times the preset's key
    "fill": ("fill", 0, 1.5),                      # shadow side, as a share of the key
    "rim": ("rim", 0, 2),                          # the edge light from behind
    "softness": ("softness", 0, 1),                # 0 hard shadows, 1 very soft
    "exposure": ("exposure", -3, 3),               # stops
    "sun_direction": ("sun_azimuth", -180, 180),   # where the sun (or the window light) comes from
    "sun_height": ("sun_height", 3, 85),
    "sun_strength": ("sun_strength", 0, 4),
    "sky": ("sky", 0, 4),                          # how bright the world outside is
    "bounce": ("bounce", 0, 1),                    # a warm board below the camera that lifts faces in a backlit room
}


def light_overrides(scene) -> dict:
    """The scene's `direction.light`, in the engine's terms. Absent keys keep the preset (and the cache) unchanged."""
    light = ((getattr(scene, "direction", None) or {}).get("light")) or {}
    out = {LIGHT_KNOBS[k][0]: v for k, v in light.items() if k in LIGHT_KNOBS}
    if light.get("practicals") is not None:
        out["practicals"] = bool(light["practicals"])
    if light.get("tint"):
        out["tint"] = light["tint"]
    return out


# Gestures: the body parts they use (two gestures in one line may not share a part), seconds,
# and whether they play once, hold for the line, or loop.
GESTURES: dict[str, dict] = {
    "nod": {"parts": {"head"}, "seconds": 0.6, "kind": "once"},
    "shake_head": {"parts": {"head"}, "seconds": 0.8, "kind": "once"},
    "tilt_head": {"parts": {"head"}, "seconds": 0.7, "kind": "once"},
    "shrug": {"parts": {"shoulders", "left_arm", "right_arm"}, "seconds": 1.0, "kind": "once"},
    "point": {"parts": {"right_arm"}, "seconds": 0.9, "kind": "once"},
    "wave": {"parts": {"right_arm"}, "seconds": 1.2, "kind": "once"},
    "open_palms": {"parts": {"left_arm", "right_arm"}, "seconds": 0.9, "kind": "once"},
    "thumbs_up": {"parts": {"right_arm"}, "seconds": 0.8, "kind": "once"},
    "hand_on_chin": {"parts": {"right_arm"}, "seconds": 0.0, "kind": "hold"},
    "arms_folded": {"parts": {"left_arm", "right_arm"}, "seconds": 0.0, "kind": "hold"},
    "phone_to_ear": {"parts": {"right_arm"}, "seconds": 0.0, "kind": "hold", "prop": "phone"},
    "typing": {"parts": {"left_arm", "right_arm"}, "seconds": 0.0, "kind": "loop", "prop": "laptop"},
    "hold_mug": {"parts": {"right_arm"}, "seconds": 0.0, "kind": "hold", "prop": "mug"},
    "sip": {"parts": {"right_arm"}, "seconds": 1.6, "kind": "once", "prop": "mug"},
    "check_phone": {"parts": {"right_arm", "head"}, "seconds": 0.0, "kind": "hold", "prop": "phone"},
    "lean_in": {"parts": {"torso"}, "seconds": 0.8, "kind": "once"},
    "laugh": {"parts": {"head", "torso"}, "seconds": 1.4, "kind": "once"},
    "turn_to": {"parts": {"head", "torso"}, "seconds": 0.6, "kind": "once"},
    "sit_down": {"parts": {"torso", "legs"}, "seconds": 1.2, "kind": "once", "mark": "seat"},
    "stand_up": {"parts": {"torso", "legs"}, "seconds": 1.2, "kind": "once", "mark": "seat"},
    "walk_in": {"parts": {"legs", "torso"}, "seconds": 2.0, "kind": "once"},
    "walk_out": {"parts": {"legs", "torso"}, "seconds": 2.0, "kind": "once"},
}
EMOTIONS = ("neutral", "happy", "worried", "surprised", "suspicious", "confident", "embarrassed", "relieved",
            # the clay engine's finer shades
            "grin", "shock", "sad", "smug", "deadpan", "think", "annoyed", "recognise", "concern", "hesitate", "warm", "wince", "tender")
# Sets: the places a character can stand or sit, the props on hand, and whether there is a door.
SETS: dict[str, dict] = {
    "office": {"marks": ["desk", "desk_2", "standing_left", "standing_right", "window", "door"],
               "seats": ["desk", "desk_2"], "props": ["laptop", "laptop_2", "phone", "mug", "badge", "printer",
                                                      "plant", "poster"], "door": True},
    "reception": {"marks": ["counter", "visitor", "standing_left", "standing_right", "door"], "seats": [],
                  "props": ["badge", "badge_reader", "phone", "visitor_book", "plant", "poster", "monitor"],
                  "door": True},
    "meeting_room": {"marks": ["head_of_table", "left_seat", "right_seat", "screen", "door"],
                     "seats": ["head_of_table", "left_seat", "right_seat"],
                     "props": ["laptop", "phone", "mug", "screen", "poster"], "door": True},
    "home_desk": {"marks": ["desk", "sofa", "sofa_side", "window"], "seats": ["desk", "sofa"],
                  "props": ["laptop", "phone", "mug", "plant", "router"], "door": False, "clock": True},
    "cafe": {"marks": ["table_left", "table_right", "table_left_2", "table_right_2", "counter", "door"],
             "seats": ["table_left", "table_right", "table_left_2", "table_right_2"],
             "props": ["laptop", "phone", "mug", "wifi_sign"], "door": True},
    "corridor": {"marks": ["left", "centre", "right", "door"], "seats": [],
                 "props": ["badge", "phone", "poster", "badge_reader"], "door": True},
    "street": {"marks": ["pavement_left", "pavement_right", "bench", "bus_stop", "shop_door", "far_left", "far_right"],
               "seats": ["bench"], "props": ["phone", "car", "bus_stop"], "door": False},
    "classroom": {"marks": ["teacher", "board", "teacher_desk", "front_desk_left", "front_desk_right", "standing_left",
                            "standing_right", "door"], "seats": ["teacher_desk", "front_desk_left", "front_desk_right"],
                  "props": ["board", "laptop", "map", "phone"], "door": True, "clock": True},
    "studio": {"marks": ["centre"], "seats": [], "props": [], "door": False},
}
# Dressing that moves, asked for by name (`direction.dressing`). Built by code; nothing is loaded.
DRESSING: dict[str, str] = {
    "steam": "vapour rising off every hot drink on the set",
    "birds": "birds crossing the sky outside the windows (or over a street)",
}

WINDOWED = {"office", "reception", "home_desk", "cafe"}   # sets with a window in the back wall
# seats long enough for two, side by side (a sofa, a bench); every other mark holds one body
SEAT_ROOM = {"home_desk": {"sofa": 2}, "street": {"bench": 2}}
# seats that have a table in front of them (typing needs one)
TABLE_SEATS = {"office": {"desk", "desk_2"}, "meeting_room": {"head_of_table", "left_seat", "right_seat"}, "home_desk": {"desk"},
               "cafe": {"table_left", "table_right", "table_left_2", "table_right_2"},
               "classroom": {"teacher_desk", "front_desk_left", "front_desk_right"}}

# Things on each set that can move on a track (`direction.props`): real objects, not just a place to look at.
MOVABLE: dict[str, set[str]] = {
    "office": {"laptop", "laptop_2", "printer"}, "reception": {"monitor"}, "meeting_room": {"laptop", "screen"},
    "home_desk": {"laptop", "router"}, "cafe": {"laptop", "wifi_sign"}, "corridor": {"poster"}, "street": {"bus_stop"},
    "classroom": {"board", "laptop", "map"}, "studio": set(),
}
PROP_MOVES = {"open": "a laptop's lid opens", "close": "a laptop's lid closes", "slide": "moves by `by: [x, y, z]`",
              "turn": "turns by `deg` degrees", "hide": "is taken away", "show": "is put back"}

# What a wall clock reads when the scene does not say (`direction.clock: "17:45"`): the scene's time of day.
CLOCK_AT = {"morning": "08:40", "day": "13:15", "evening": "18:25", "night": "22:50"}


def clock_time(scene) -> str | None:
    """HH:MM for the wall clock of the scene's set, or None when the set hangs no clock."""
    d = scene.direction or {}
    set_name = d.get("set") or _default_set(scene)
    if not SETS.get(set_name, {}).get("clock"):
        return None
    return d.get("clock") or CLOCK_AT.get((scene.setting or {}).get("time_of_day", "day"), "13:15")


# Transitions: a clean cut unless a story event motivates something else. No wipes or spins.
TRANSITIONS: dict[str, str] = {
    "cut": "a clean cut (the default)",
    "match_cut": "a cut that matches a shape or movement across the two shots",
    "follow_object": "the camera follows a named object into the new scene (needs `object`)",
    "door_reveal": "a door opens onto the new scene (the set needs a door)",
    "fade_from_black": "only to open the film, or after a jump in time (`time_jump: true`)",
}
WORDS_PER_SECOND = 2.6


@dataclass
class Problem:
    level: str  # error | warning
    where: str
    message: str
    hint: str | None = None


@dataclass
class Shot:
    lines: list[str]
    camera: str
    who: list[str]
    focus: str | None
    move: str = "static"
    seconds: float = 0.0
    lens: int = 0
    height: str = "eye"
    fstop: float = 4.0
    acts: dict[str, list[str]] = field(default_factory=dict)  # line id -> gestures
    reason: str = ""
    position: list[float] | None = None  # the camera's exact place in the set, when the scene gives one
    aim: list[float] | None = None  # and the point it looks at
    part: list[float] | None = None  # a piece of one line [from, to] as fractions: a cut inside the line
    fallback: str = "two_shot"  # what an over-the-shoulder becomes when it would see the speaker from behind


@dataclass
class ScenePlan:
    scene: str
    set: str
    lighting: str
    transition_in: str
    sides: dict[str, str]
    shots: list[Shot]
    light: list[str] = field(default_factory=list)   # the light knobs this scene turns (`direction.light`)


def _suggest(value: str, choices) -> str:
    near = difflib.get_close_matches(str(value), list(choices), n=2, cutoff=0.5)
    return (f"Did you mean {' or '.join(near)}? " if near else "") + f"Choose from: {', '.join(sorted(choices))}."


def _estimate(line) -> float:
    if line.is_card:
        return float((line.card or {}).get("seconds") or 3.0)
    return round(0.4 + len((line.say or "").split()) / WORDS_PER_SECOND, 2)


def _on_list(value) -> list[str]:
    if value is None:
        return []
    return [value] if isinstance(value, str) else list(value)


# --------------------------------------------------------------------------- validation
def validate(project) -> list[Problem]:
    """Check every direction a project gives. Unknown names are errors, with the closest match."""
    out: list[Problem] = []
    scenes = [s for s in project.scenes if s.enabled]
    for idx, s in enumerate(scenes):
        d = s.direction or {}
        where = f"{s.id}.direction"
        set_name = d.get("set") or _default_set(s)
        if set_name not in SETS:
            out.append(Problem("error", f"{where}.set", f"Unknown set '{set_name}'.", _suggest(set_name, SETS)))
            set_info = {"marks": [], "seats": [], "props": [], "door": False}
        else:
            set_info = SETS[set_name]
        if d.get("lighting") and d["lighting"] not in LIGHTING:
            out.append(Problem("error", f"{where}.lighting", f"Unknown lighting '{d['lighting']}'.",
                               _suggest(d["lighting"], LIGHTING)))
        present = _present(s, d)
        for cid in present:
            if cid not in project.characters:
                out.append(Problem("error", f"{where}.extras", f"No character '{cid}' in the project.",
                                   _suggest(cid, project.characters)))
        for cid, mark in (d.get("blocking") or {}).items():
            if cid not in present:
                out.append(Problem("error", f"{where}.blocking.{cid}", f"'{cid}' is not in this scene.",
                                   "Add them to `extras`, or give them a line."))
            if set_info["marks"] and mark not in set_info["marks"]:
                out.append(Problem("error", f"{where}.blocking.{cid}", f"The {set_name} set has no mark '{mark}'.",
                                   _suggest(mark, set_info["marks"])))
        for cid, g in (d.get("business") or {}).items():
            if cid not in present:
                out.append(Problem("error", f"{where}.business.{cid}", f"'{cid}' is not in this scene.", "Add them to `extras`."))
            holds = sorted(k for k, v in GESTURES.items() if v["kind"] in ("hold", "loop"))
            if g not in holds:
                out.append(Problem("error", f"{where}.business.{cid}", f"'{g}' is not something to be doing as a scene opens.",
                                   _suggest(g, holds)))
        tr = d.get("transition_in", "cut")
        if tr not in TRANSITIONS:
            out.append(Problem("error", f"{where}.transition_in", f"Unknown transition '{tr}'.", _suggest(tr, TRANSITIONS)))
        elif tr == "door_reveal" and not set_info["door"]:
            out.append(Problem("error", f"{where}.transition_in", f"The {set_name} set has no door to open.",
                               "Use a cut, or a set with a door."))
        elif tr == "follow_object":
            obj = d.get("object")
            if not obj:
                out.append(Problem("error", f"{where}.object", "follow_object needs the `object` to follow."))
            elif obj not in set_info["props"]:
                out.append(Problem("error", f"{where}.object", f"The {set_name} set has no '{obj}'.",
                                   _suggest(obj, set_info["props"])))
        elif tr == "fade_from_black" and idx > 0 and not d.get("time_jump"):
            out.append(Problem("error", f"{where}.transition_in", "A fade from black is only for the first scene or a "
                               "jump in time.", "Add `time_jump: true` if time has passed, or use a cut."))
        end = d.get("end_with") or {}
        if end.get("camera") and end["camera"] not in SHOTS:
            out.append(Problem("error", f"{where}.end_with.camera", f"Unknown camera '{end['camera']}'.", _suggest(end["camera"], SHOTS)))
        if end.get("move") and end["move"] not in MOVES:
            out.append(Problem("error", f"{where}.end_with.move", f"Unknown camera move '{end['move']}'.", _suggest(end["move"], MOVES)))
        for item in d.get("dressing") or []:
            if item not in DRESSING:
                out.append(Problem("error", f"{where}.dressing", f"Unknown dressing '{item}'.", _suggest(item, DRESSING)))
            elif item == "birds" and set_name not in WINDOWED and set_name != "street":
                out.append(Problem("warning", f"{where}.dressing", f"The {set_name} set has no window to see birds through.",
                                   "Birds show in: " + ", ".join(sorted(WINDOWED | {"street"})) + "."))
            elif item == "steam" and "mug" not in set_info["props"]:
                out.append(Problem("warning", f"{where}.dressing", f"The {set_name} set has no mug to steam."))
        for n, mv in enumerate(d.get("props") or [], 1):
            wp = f"{where}.props[{n}]"
            if mv.get("thing") not in MOVABLE.get(set_name, set()):
                out.append(Problem("error", f"{wp}.thing", f"'{mv.get('thing')}' cannot move on the {set_name} set.",
                                   "Things that can: " + (", ".join(sorted(MOVABLE.get(set_name, set()))) or "none") + "."))
            ids = [ln.id for ln in s.lines]
            if mv.get("line") not in ids:
                out.append(Problem("error", f"{wp}.line", f"No line '{mv.get('line')}' in this scene.", _suggest(mv.get("line"), ids)))
            do = mv.get("do")
            if do not in PROP_MOVES:
                out.append(Problem("error", f"{wp}.do", f"Unknown move '{do}'.", _suggest(do, PROP_MOVES)))
            elif do in ("open", "close") and not str(mv.get("thing", "")).startswith("laptop"):
                out.append(Problem("error", f"{wp}.do", f"Only a laptop can {do}.", "Use slide, turn, hide or show."))
            elif do == "slide" and not mv.get("by"):
                out.append(Problem("error", f"{wp}.by", "A slide needs `by: [x, y, z]`."))
            elif do == "turn" and mv.get("deg") is None:
                out.append(Problem("error", f"{wp}.deg", "A turn needs `deg`."))
        if d.get("clock") and not SETS.get(set_name, {}).get("clock"):
            out.append(Problem("warning", f"{where}.clock", f"The {set_name} set has no wall clock; `clock` does nothing here.",
                               "Clocks hang in: " + ", ".join(k for k, v in SETS.items() if v.get("clock")) + "."))
        if d.get("open_with") and d["open_with"] not in SHOTS:
            out.append(Problem("error", f"{where}.open_with", f"Unknown camera '{d['open_with']}'.",
                               _suggest(d["open_with"], SHOTS)))
        out += _staging(s, d, set_info, set_name)
        out += _walk_times(project, s, d, set_name)
        out += _guests(project, s, d, set_info, present)
        line_ids = [ln.id for ln in s.lines]
        covered: dict[str, int] = {}
        pieces: dict[str, list[tuple[float, float, str]]] = {}
        for n, shot in enumerate(d.get("shots") or [], 1):
            w = f"{where}.shots[{n}]"
            part = shot.get("part")
            if part is not None:
                if len(shot.get("lines") or []) != 1:
                    out.append(Problem("error", f"{w}.part", "A shot with `part` films a piece of one line.",
                                       "Give it exactly one line."))
                elif not (0 <= part[0] < part[1] <= 1):
                    out.append(Problem("error", f"{w}.part", "`part` is [from, to] with 0 <= from < to <= 1.",
                                       "For example [0, 0.6] and then [0.6, 1]."))
                else:
                    pieces.setdefault(shot["lines"][0], []).append((float(part[0]), float(part[1]), w))
            for lid in shot.get("lines") or []:
                if lid not in line_ids:
                    out.append(Problem("error", w, f"No line '{lid}' in this scene.", _suggest(lid, line_ids)))
                elif lid in covered and not (part is not None and lid in pieces):
                    out.append(Problem("error", w, f"Line '{lid}' is already in shot {covered[lid]}."))
                else:
                    covered.setdefault(lid, n)
            out += _check_shot(shot, w, present, set_info, set_name)
            secs = shot.get("seconds")
            if secs:
                need = sum(_estimate(ln) for ln in s.lines if ln.id in (shot.get("lines") or []))
                if secs < need:
                    out.append(Problem("error", f"{w}.seconds", f"The dialogue in this shot needs about {need:.1f} s, "
                                       f"longer than {secs} s.", "Lengthen the shot or split the lines."))
        for lid, ps in pieces.items():
            ps.sort()
            if ps[0][0] != 0 or ps[-1][1] != 1 or any(a[1] != b[0] for a, b in zip(ps, ps[1:], strict=False)):
                out.append(Problem("error", ps[0][2] + ".part", f"The pieces of line '{lid}' must run from 0 to 1 "
                                   "without gaps or overlaps.", "For example [0, 0.6] in one shot and [0.6, 1] in the next."))
        order = [covered[lid] for lid in line_ids if lid in covered]
        if order != sorted(order):
            out.append(Problem("error", f"{where}.shots", "Shots must follow the order of the lines."))
        for ln in s.lines:
            w = f"{s.id}.{ln.id}"
            if ln.camera and ln.camera not in SHOTS:
                out.append(Problem("error", f"{w}.camera", f"Unknown camera '{ln.camera}'.", _suggest(ln.camera, SHOTS)))
            used: dict[str, str] = {}
            for g in ln.act or []:
                if g not in GESTURES:
                    out.append(Problem("error", f"{w}.act", f"Unknown gesture '{g}'.", _suggest(g, GESTURES)))
                    continue
                info = GESTURES[g]
                for part in info["parts"]:
                    if part in used:
                        out.append(Problem("error", f"{w}.act", f"'{g}' and '{used[part]}' both need the {part.replace('_', ' ')}.",
                                           "Give them to different lines."))
                    used[part] = g
                if info.get("prop") and info["prop"] not in set_info["props"]:
                    out.append(Problem("error", f"{w}.act", f"'{g}' needs a {info['prop']}, and the {set_name} set has none.",
                                       f"Props here: {', '.join(set_info['props']) or 'none'}."))
                if info.get("mark") == "seat" and not set_info["seats"]:
                    out.append(Problem("error", f"{w}.act", f"'{g}' needs somewhere to sit; the {set_name} set has no seats."))
            if ln.emotion and ln.emotion not in EMOTIONS:
                out.append(Problem("warning", f"{w}.emotion", f"'{ln.emotion}' is not an expression the clay renderer "
                                   "knows; it will look neutral.", _suggest(ln.emotion, EMOTIONS)))
            if ln.go and set_info["marks"] and ln.go not in set_info["marks"]:
                out.append(Problem("error", f"{w}.go", f"The {set_name} set has no mark '{ln.go}'.", _suggest(ln.go, set_info["marks"])))
            if ln.to and ln.to not in present:
                out.append(Problem("error", f"{w}.to", f"'{ln.to}' is not in this scene.", "Add them to `extras`."))
            for n, b in enumerate(getattr(ln, "beats", None) or [], 1):
                wb = f"{w}.beats[{n}]"
                who = b.get("who") or ln.who
                if who not in present:
                    out.append(Problem("error", f"{wb}.who", f"'{who}' is not in this scene.", _suggest(who, present)))
                g = b.get("act")
                if g and g not in GESTURES:
                    out.append(Problem("error", f"{wb}.act", f"Unknown gesture '{g}'.", _suggest(g, GESTURES)))
                elif g and GESTURES[g].get("prop") and GESTURES[g]["prop"] not in set_info["props"]:
                    out.append(Problem("error", f"{wb}.act", f"'{g}' needs a {GESTURES[g]['prop']}, and the {set_name} set has none."))
                elif g in ("sit_down", "stand_up", "walk_in", "walk_out"):
                    out.append(Problem("error", f"{wb}.act", f"'{g}' moves someone across the set; give it to a line's `act`.",
                                       "Beats are for business in place: a nod, a look, a mug, a phone."))
                if b.get("feeling") and b["feeling"] not in EMOTIONS:
                    out.append(Problem("warning", f"{wb}.feeling", f"'{b['feeling']}' is not an expression the clay renderer "
                                       "knows; it will look neutral.", _suggest(b["feeling"], EMOTIONS)))
    return out


def _guests(project, s, d: dict, set_info: dict, present) -> list[Problem]:
    """An imported model (look.model) stands, walks, turns, looks, talks and gestures, but cannot sit: say so before
    filming, where it is asked for, instead of a shot refused because a body stands inside a sofa."""
    out: list[Problem] = []
    seats = set(set_info.get("seats") or [])
    guests = {c for c in present if c in project.characters and (project.characters[c].look or {}).get("model")}
    for cid in sorted(guests):
        mark = (d.get("blocking") or {}).get(cid)
        if mark in seats:
            out.append(Problem("error", f"{s.id}.direction.blocking.{cid}", f"'{cid}' is an imported model, and imported "
                               f"models do not sit: {mark} is a seat.", "Give them a standing mark."))
    for ln in s.lines:
        if ln.who in guests and ("sit_down" in (ln.act or []) or (ln.go and ln.go in seats)):
            out.append(Problem("error", f"{s.id}.{ln.id}", f"'{ln.who}' is an imported model, and imported models do not sit.",
                               "Leave out sit_down, or send them to a standing mark."))
    return out


def _staging(s, d: dict, set_info: dict, set_name: str) -> list[Problem]:
    """What a body cannot do: two people on one mark, a seat already taken, standing up without sitting, typing away from
    a desk, speaking after walking out or before walking in. Followed line by line through the scene."""
    out: list[Problem] = []
    where = f"{s.id}.direction"
    seats = set(set_info.get("seats") or [])
    desks = {m for m in seats if m in TABLE_SEATS.get(set_name, set())}
    blocking = d.get("blocking") or {}
    room = SEAT_ROOM.get(set_name, {})
    by_mark: dict[str, list] = {}
    for cid, mark in blocking.items():
        held = by_mark.setdefault(mark, [])
        if len(held) >= room.get(mark, 1):
            out.append(Problem("error", f"{where}.blocking.{cid}", f"'{cid}' and '{held[0]}' are both on the {mark} mark: "
                               + ("it seats two at most." if room.get(mark, 1) > 1 else "two bodies cannot stand or sit in one place."),
                               "Give one of them another mark."))
        held.append(cid)
    arrives = {ln.who for ln in s.lines if "walk_in" in (ln.act or [])}
    seated = {cid for cid, mark in blocking.items() if mark in seats and cid not in arrives}
    taken: dict[str, list] = {}
    for cid, mark in blocking.items():
        if mark in seats:
            taken.setdefault(mark, []).append(cid)

    def holder(mark, who):
        return next((c for c in taken.get(mark, []) if c != who), None) if len(taken.get(mark, [])) >= room.get(mark, 1) else None

    def leave(who):
        for m_ in list(taken):
            if who in taken[m_]:
                taken[m_].remove(who)
    gone: dict[str, str] = {}
    spoke: set[str] = set()
    for ln in s.lines:
        w = f"{s.id}.{ln.id}"
        acts = ln.act or []
        if ln.who in gone:
            out.append(Problem("error", w, f"'{ln.who}' walked out in line '{gone[ln.who]}' and cannot speak here.",
                               "Move the walk_out to their last line, or give this line to someone still in the room."))
        if "walk_in" in acts and ln.who in spoke:
            out.append(Problem("error", f"{w}.act", f"'{ln.who}' speaks before this line, so cannot walk in here.",
                               "Put walk_in on their first line."))
        if ln.who:
            spoke.add(ln.who)
        for b in getattr(ln, "beats", None) or []:
            if (b.get("who") or ln.who) in gone:
                out.append(Problem("error", f"{w}.beats", f"'{b.get('who') or ln.who}' has walked out and cannot act here."))
        if "stand_up" in acts and ln.who not in seated:
            out.append(Problem("warning", f"{w}.act", f"'{ln.who}' is not sitting here, so stand_up does nothing.",
                               "Block them to a seat, or give them sit_down first."))
        if "sit_down" in acts:
            free = [m for m in seats if len(taken.get(m, [])) < room.get(m, 1)]
            if ln.who in seated:
                out.append(Problem("warning", f"{w}.act", f"'{ln.who}' is already sitting, so sit_down does nothing."))
            elif not free:
                who_where = "; ".join(" and ".join(c) + " on " + m for m, c in taken.items() if c) or "it has none"
                out.append(Problem("error", f"{w}.act", f"There is no free seat for '{ln.who}' on the {set_name} set: {who_where}.",
                                   "Free a seat (stand_up, or another mark), or leave out sit_down."))
            else:
                taken.setdefault(free[0], []).append(ln.who)
                seated.add(ln.who)
        if "stand_up" in acts and ln.who in seated:
            seated.discard(ln.who)
            leave(ln.who)
        if ln.go:
            if ln.go in seats:
                other = holder(ln.go, ln.who)
                if other:
                    out.append(Problem("error", f"{w}.go", f"{other} is sitting on {ln.go} and there is no room beside them: "
                                       f"'{ln.who}' cannot be sent there.", "Send them to a free seat or a standing mark."))
                else:
                    leave(ln.who)
                    taken.setdefault(ln.go, []).append(ln.who)
                    seated.add(ln.who)
            else:
                seated.discard(ln.who)
                leave(ln.who)
        if "typing" in acts:
            mark = next((m for m, c in taken.items() if ln.who in c), None)
            if mark is None or mark not in desks:
                out.append(Problem("warning", f"{w}.act", f"'{ln.who}' is not sitting at a desk, so their hands have no table "
                                   "to type on: they mime it in the air.", "Block them to a seat at a table: "
                                   + (", ".join(sorted(desks)) or f"the {set_name} set has none") + "."))
        if "walk_out" in acts:
            gone[ln.who] = ln.id
            seated.discard(ln.who)
            leave(ln.who)
    for cid, g in (d.get("business") or {}).items():
        if g == "typing" and blocking.get(cid) not in desks:
            out.append(Problem("warning", f"{where}.business.{cid}", f"'{cid}' types as the scene opens but is not at a desk.",
                               "Block them to a seat at a table: " + (", ".join(sorted(desks)) or "this set has none") + "."))
    return out


# How the clay film times a scene and a walk (stopmotion._gesture_keys, timeline.line_beat, engine/clay/acting.Actor.walk):
# a line is a short breath and then at least a second; a walk takes its length over the walker's speed, plus 8 frames to
# set off and stop; sitting takes the walker's own sit time. The film runs at 24 frames a second.
FILM_FPS = 24
LEAD_IN_S = 0.12
MIN_LINE_S = 1.0
WALK_IN_SPEED = .095
SLACK_S = 0.25      # a walk short by less than this is lost in how long the line is really spoken


def _walk_times(project, s, d: dict, set_name: str) -> list[Problem]:
    """A clay film drops a walk that is not finished when the same person is given their next direction (told to stand up
    on the way to a seat, sent somewhere else before arriving), and its log says so. This says it before filming: each
    walk is timed on the lines it has, as straight as it can go (a real route round the furniture is only longer), so a
    warning here is a walk that cannot finish however it is routed."""
    from . import setmarks
    from .claydesign import acting_style

    marks = setmarks.marks().get(set_name)
    if not marks:
        return []
    out: list[Problem] = []
    blocking = d.get("blocking") or {}
    gap = float((project.data.get("speech") or {}).get("gap_seconds", 0.35))
    pos: dict[str, tuple] = {c: marks[m]["pos"] for c, m in blocking.items() if m in marks}
    taken = {m for m in blocking.values() if m in marks and marks[m]["seat"]}
    busy: dict[str, tuple] = {}      # who -> (when the last direction is done, what it was, its line)
    pace: dict[str, tuple] = {}

    def style(cid):
        if cid not in pace:
            try:
                st = acting_style(project, cid)
            except Exception:       # a character the engine cannot style is reported elsewhere; time it as anyone
                st = {}
            pace[cid] = (float(st.get("speed") or .075), int(st.get("sit") or 22))
        return pace[cid]

    def walk_s(cid, a, b, speed=None):
        dist = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** .5
        return 0.0 if dist < .05 else (dist / (speed or style(cid)[0]) + 8) / FILM_FPS

    def told(cid, at, what, ln):
        done = busy.get(cid)
        if done and at + SLACK_S < done[0]:
            short = done[0] - at
            out.append(Problem("warning", f"{s.id}.{ln.id}",
                               f"'{cid}': told to {what} at frame {int(at * FILM_FPS)}, before the last direction was done "
                               f"({done[1]}, line '{done[2]}' needs about {short:.1f} s more, even walking straight there).",
                               f"Give line '{done[2]}' or the lines after it more time (more words, or pause_after), "
                               "or a nearer mark."))

    t = 0.0
    for ln in s.lines:
        if ln.is_card:
            t += float((ln.card or {}).get("seconds") or 3.0)
            continue
        start = t + LEAD_IN_S
        end = start + max(_estimate(ln) + (gap if ln.pause_after is None else float(ln.pause_after)), MIN_LINE_S)
        who, acts = ln.who, ln.act or []
        if who and "walk_in" in acts and "door" in marks and who in pos:
            at = start + 10 / FILM_FPS
            busy[who] = (at + walk_s(who, marks["door"]["pos"], pos[who], WALK_IN_SPEED), "walking in", ln.id)
        if who and "stand_up" in acts:
            told(who, start, "stand up", ln)
            busy.pop(who, None)
        if who and "sit_down" in acts and who in pos:
            told(who, start, "sit down", ln)
            free = [m for m, v in marks.items() if v["seat"] and m not in taken]
            if free:
                seat = min(free, key=lambda m: (marks[m]["pos"][0] - pos[who][0]) ** 2 + (marks[m]["pos"][1] - pos[who][1]) ** 2)
                taken.add(seat)
                busy[who] = (start + walk_s(who, pos[who], marks[seat]["pos"]) + style(who)[1] / FILM_FPS,
                             f"sitting down at {seat}", ln.id)
                pos[who] = marks[seat]["pos"]
        if who and ln.go in marks and who in pos:
            at = start - 8 / FILM_FPS
            told(who, at, f"walk to {ln.go}", ln)
            sit = style(who)[1] / FILM_FPS if marks[ln.go]["seat"] else 0.0
            busy[who] = (at + walk_s(who, pos[who], marks[ln.go]["pos"]) + sit, f"the walk to {ln.go}", ln.id)
            pos[who] = marks[ln.go]["pos"]
        if who and "walk_out" in acts:
            told(who, end - 6 / FILM_FPS, "walk out", ln)
            busy.pop(who, None)
        t = end
    return out


def _check_shot(shot: dict, w: str, present: list[str], set_info: dict, set_name: str) -> list[Problem]:
    out = []
    cam = shot.get("camera", "medium")
    if cam not in SHOTS:
        return [Problem("error", f"{w}.camera", f"Unknown camera '{cam}'.", _suggest(cam, SHOTS))]
    on = _on_list(shot.get("who"))
    if cam == "insert":
        if len(on) != 1 or on[0] not in set_info["props"]:
            out.append(Problem("error", f"{w}.who", "An insert shot shows one prop of the set.",
                               f"Props here: {', '.join(set_info['props']) or 'none'}."))
    else:
        for cid in on:
            if cid not in present:
                out.append(Problem("error", f"{w}.who", f"'{cid}' is not in this scene.", _suggest(cid, present)))
        spec = SHOTS[cam]
        if on and not (spec["min"] <= len(on) <= spec["max"]):
            out.append(Problem("error", f"{w}.who", f"A {cam} shot shows {spec['min']}-{spec['max']} characters, "
                               f"not {len(on)}."))
    focus = shot.get("focus")
    if focus and focus not in on:
        out.append(Problem("error", f"{w}.focus", f"The focus '{focus}' is not in the shot.", "Focus on someone in `who`."))
    if shot.get("move", "static") not in MOVES:
        out.append(Problem("error", f"{w}.move", f"Unknown camera move '{shot['move']}'.", _suggest(shot["move"], MOVES)))
    if bool(shot.get("position")) != bool(shot.get("aim")):
        out.append(Problem("error", w, "A camera `position` needs an `aim`, and an `aim` a `position`.", "Give both, as [x, y, z]."))
    if shot.get("height", "eye") not in HEIGHTS:
        out.append(Problem("error", f"{w}.height", f"Unknown camera height '{shot['height']}'.", _suggest(shot["height"], HEIGHTS)))
    return out


# --------------------------------------------------------------------------- planning
def _default_set(scene) -> str:
    backdrop = (scene.setting or {}).get("backdrop") or "office"
    return backdrop if backdrop in SETS else "office"


def _default_lighting(scene) -> str:
    return {"morning": "daylight", "day": "office", "evening": "warm_interior", "night": "night_practical"}.get(
        (scene.setting or {}).get("time_of_day", "day"), "office")


def _present(scene, d: dict) -> list[str]:
    seen: list[str] = []
    for ln in scene.lines:
        for cid in (ln.who, ln.to):
            if cid and cid not in seen:
                seen.append(cid)
    for cid in d.get("extras") or []:
        if cid not in seen:
            seen.append(cid)
    return seen


def _on_stage(scene, present: list[str]) -> list[list[str]]:
    """Who is in the room for each line: someone who walks in is not there before their entrance line, and someone
    who walks out is gone after their exit line. Shots before an entrance never frame the empty spot they arrive at."""
    arrives, leaves = {}, {}
    for i, ln in enumerate(scene.lines):
        acts = ln.act or []
        if "walk_in" in acts and ln.who and ln.who not in arrives:
            arrives[ln.who] = i
        if "walk_out" in acts and ln.who:
            leaves[ln.who] = i
    return [[c for c in present if arrives.get(c, -1) <= i and leaves.get(c, len(scene.lines)) >= i]
            for i in range(len(scene.lines))]


def plan(project) -> list[ScenePlan]:
    """Direct every enabled scene: explicit shots where given, varied defaults everywhere else."""
    plans: list[ScenePlan] = []
    prev_set = None
    prev_end = None
    for s in (x for x in project.scenes if x.enabled):
        d = s.direction or {}
        set_name = d.get("set") or _default_set(s)
        present = _present(s, d)
        sides = {cid: ("left" if i % 2 == 0 else "right") for i, cid in enumerate(present)}  # screen direction holds
        stage = _on_stage(s, present)
        explicit: dict[str, list[dict]] = {}
        for shot in d.get("shots") or []:
            for lid in shot.get("lines") or []:
                explicit.setdefault(lid, []).append(shot)
        seed = int(hashlib.sha256(s.id.encode()).hexdigest()[:8], 16)
        spoken = [ln for ln in s.lines if not ln.is_card]
        last_id = spoken[-1].id if spoken else None
        shots: list[Shot] = []
        done: set[str] = set()
        for i, ln in enumerate(s.lines):
            if ln.id in done:
                continue
            if ln.id in explicit:
                for spec in sorted(explicit[ln.id], key=lambda x: (x.get("part") or [0])[0]):
                    ids = list(spec.get("lines") or [])
                    done.update(ids)
                    cam = spec.get("camera", "medium")
                    on = _on_list(spec.get("who")) or ([ln.who] if ln.who else [])
                    shots.append(_shot(s, ids, cam, on, spec.get("focus") or (on[0] if on else None),
                                       spec.get("move", "static"), spec, "as written in the scene"))
                continue
            if ln.is_card:
                shots.append(_shot(s, [ln.id], "insert", [], None, "static", {}, "an on-screen card"))
                continue
            here = stage[i] or present
            if ln.id == last_id and shots and not ln.camera:
                cam, on, move, reason = _ending(d, ln, here, prev_end, seed)
                prev_end = (cam, move)
            else:
                cam, on, move, reason = _choose(s, d, ln, i, shots, here, prev_set, set_name, last_id, seed)
            react = _reaction(d, ln, cam, here, shots, last_id, seed + i)
            if react:
                listener, at = react
                shots.append(_shot(s, [ln.id], cam, on, ln.who, move, {"part": [0, at]}, reason))
                shots.append(_shot(s, [ln.id], "reaction", [listener], listener, "static", {"part": [at, 1]},
                                   f"cut inside the line to {listener} listening, where {ln.who}'s mouth rests"))
                shots[-1].acts = {}
            else:
                shots.append(_shot(s, [ln.id], cam, on, ln.who, move, {}, reason))
        shots = _merge_holds(shots)
        for k, sh in enumerate(shots):
            if sh.camera == "over_shoulder":
                near = [x for x in (shots[k - 1] if k else None, shots[k + 1] if k + 1 < len(shots) else None) if x]
                if any(x.camera == "two_shot" and set(x.who) == set(sh.who) for x in near):
                    sh.fallback = "medium"      # a two-shot of these two is already next to it
        plans.append(ScenePlan(s.id, set_name, d.get("lighting") or _default_lighting(s),
                               d.get("transition_in", "cut"), sides, shots, sorted((d.get("light") or {}).keys())))
        prev_set = set_name
    return plans


REACT_MIN_SECONDS = 3.4   # a line shorter than this is not cut in two


def _reaction(d, ln, cam, present, shots, last_id, seed):
    """Whether to cut away to the listener part way through a line: (listener, fraction) or None.

    The line must be long enough to carry two shots, the speaker's own shot must show only the speaker, and the scene
    must not have just cut to a reaction. The cut lands between 55 and 65 % of the line; the filming snaps it to a
    drawing where the speaker's mouth is at rest. `direction.reactions: false` turns this off for a scene."""
    if d.get("reactions", True) is False or ln.id == last_id or not shots or cam not in ("close_up", "medium"):
        return None
    if ln.camera:
        return None     # the writer chose this line's camera: it holds for the whole line
    listener = ln.to if ln.to in present and ln.to != ln.who else next((c for c in present if c != ln.who), None)
    if not listener or _estimate(ln) < REACT_MIN_SECONDS:
        return None
    if any(sh.camera == "reaction" for sh in shots[-2:]):
        return None
    if shots[-1].camera == cam and shots[-1].who == [ln.who]:
        return None     # the same framing continues from the line before: the planner joins them into one shot
    return listener, round(.55 + (seed % 3) * .05, 2)


# How a scene can end, and why. The planner never ends two scenes in a row the same way.
ENDINGS = [
    ("close_up", "push_in", "the scene's last word: closer"),
    ("wide", "pull_out", "the matter is settled: we leave them in the place"),
    ("two_shot", "static", "the last word lands on both of them"),
]


def _ending(d, ln, present, prev_end, seed):
    """The last shot of a scene. `direction.end_with: {camera, move, why}` decides it; otherwise the first scene ends
    closer and each later one ends differently from the one before (a two-shot needs someone to share it with)."""
    listener = ln.to if ln.to in present and ln.to != ln.who else next((c for c in present if c != ln.who), None)
    want = d.get("end_with")
    if want:
        cam = want.get("camera", "close_up")
        on = present if cam in ("wide", "establishing") else ([ln.who, listener] if SHOTS[cam]["min"] == 2 and listener
                                                              else [ln.who])
        return cam, on, want.get("move", "static"), want.get("why") or "the scene asks to end this way"
    options = [e for e in ENDINGS if (e[0], e[1]) != prev_end and (e[0] != "two_shot" or listener)]
    cam, move, why = ENDINGS[0] if prev_end is None else options[seed % len(options)]
    on = present if cam == "wide" else ([ln.who, listener] if cam == "two_shot" else [ln.who])
    return cam, on, move, why


def _choose(s, d, ln, i, shots, present, prev_set, set_name, last_id, seed):
    listener = ln.to or next((c for c in present if c != ln.who), None)
    if ln.camera:
        on = [ln.who, listener] if SHOTS[ln.camera]["min"] == 2 and listener else [ln.who]
        return ln.camera, on, "static", "the line asks for this camera"
    if not shots:
        if d.get("open_with"):
            opener, why = d["open_with"], "the scene asks to open this way"
        elif set_name != prev_set:
            # the opening shot (the scene's title) has shown the place: the first line shows the people in it
            opener, why = "wide", "a new place: everyone in it, full figure"
        else:  # the same place at a new moment: vary how we come back in
            words = len((ln.say or "").split())
            options = [("wide", "the same place, a new moment"), ("establishing", "time has moved on"),
                       ("medium", "straight into the conversation")]
            if words <= 8:
                options.append(("close_up", "a short first line: open on the face"))
            opener, why = options[seed % len(options)]
        on = present if opener in ("establishing", "wide") else [ln.who]
        return opener, on, "static", why
    spoken_before = {x.who for x in s.lines[:i]}
    if ln.who not in spoken_before:
        return ("wide" if len(present) > 2 else "medium"), (present if len(present) > 2 else [ln.who]), "static", \
            f"{ln.who} joins the conversation: seen in context"
    prev = s.lines[i - 1] if i else None
    words = len((ln.say or "").split())
    if shots[-1].camera == "reaction" and shots[-1].who == [ln.who]:
        # we cut to this person listening; now they answer: a size wider, so the cut reads as a cut
        return "medium", [ln.who], "static", "the listener answers: wider than the reaction"
    if words <= 6 and ((ln.say or "").rstrip().endswith("!") or ln.emotion in ("surprised", "shocked")) and \
            not (shots and shots[-1].camera in ("close_up", "extreme_close_up") and shots[-1].who == [ln.who]):
        return "extreme_close_up", [ln.who], "static", "a short, sharp line: on the eyes"
    if prev is not None and (prev.say or "").rstrip().endswith("?") and prev.who != ln.who:
        return "close_up", [ln.who], "static", "an answer to a question"
    if (ln.say or "").rstrip().endswith("?") and listener:
        return "over_shoulder", [ln.who, listener], "static", "a question, seen past the listener"
    rotation = ["two_shot", "medium", "over_shoulder", "medium", "wide", "close_up"] if len(present) == 2 else \
               ["medium", "wide", "medium", "close_up", "two_shot", "medium"]
    cam = rotation[(seed + i) % len(rotation)]
    if words > 22 and cam in ("close_up", "extreme_close_up"):
        cam = "medium"  # room for the hands in a long explanation
    recent = [x.camera for x in shots[-2:]]
    if len(recent) == 2 and recent[0] == recent[1] == cam:
        cam = next(c for c in rotation if c != cam)  # never three of the same in a row
    if cam in ("two_shot", "over_shoulder"):
        on = [ln.who, listener] if listener else [ln.who]
        if len(on) < 2:
            cam = "medium"
    else:
        on = present if cam == "wide" else [ln.who]
    return cam, on, "static", "variety within the conversation"


def _shot(s, ids, cam, on, focus, move, spec, reason) -> Shot:
    lines = [ln for ln in s.lines if ln.id in ids]
    info = SHOTS.get(cam, SHOTS["medium"])
    part = list(spec["part"]) if spec.get("part") is not None else None
    secs = spec.get("seconds") or round(sum(_estimate(ln) for ln in lines) * ((part[1] - part[0]) if part else 1), 2)
    return Shot(lines=list(ids), camera=cam, who=list(on), focus=focus, move=move, seconds=secs,
                lens=int(spec.get("lens_mm") or info["lens"]), height=spec.get("height", "eye"),
                fstop=float(spec.get("fstop") or info["fstop"]),
                acts={ln.id: list(ln.act) for ln in lines if ln.act}, reason=reason,
                position=list(spec["position"]) if spec.get("position") else None, aim=list(spec["aim"]) if spec.get("aim") else None,
                part=part)


MAX_HOLD = 12.0  # seconds a held static shot may run before the planner cuts


def _merge_holds(shots: list[Shot]) -> list[Shot]:
    """Avoid jump cuts: consecutive shots with the same framing of the same people become one shot.

    A static hold is cut after about 12 seconds (the next line gets another angle); a framing that
    ends in a push-in is one continuous move, so it always joins.
    """
    out: list[Shot] = []
    for sh in shots:
        last = out[-1] if out else None
        same = (last is not None and last.camera == sh.camera and last.who == sh.who and last.camera != "insert"
                and "as written in the scene" not in (last.reason, sh.reason) and not last.part and not sh.part)
        if same and (sh.move == "push_in" or last.seconds + sh.seconds <= MAX_HOLD):
            last.lines += sh.lines
            last.seconds = round(last.seconds + sh.seconds, 2)
            last.acts.update(sh.acts)
            if sh.move != "static":
                last.move, last.reason = sh.move, sh.reason
        elif same:  # too long to hold: same people, another angle
            alt = {"close_up": "medium", "medium": "close_up", "two_shot": "over_shoulder", "over_shoulder": "two_shot",
                   "wide": "medium", "establishing": "wide"}.get(sh.camera, "medium")
            info = SHOTS[alt]
            sh.camera, sh.lens, sh.fstop = alt, info["lens"], info["fstop"]
            if not info["min"] <= len(sh.who) <= max(info["max"], 1):
                sh.who = sh.who[:1]
            sh.reason = "a long hold: another angle on the same moment"
            out.append(sh)
        else:
            out.append(sh)
    return out


def describe(plans: list[ScenePlan]) -> str:
    """A readable shot list: what a director would hand the camera crew."""
    rows = []
    for p in plans:
        lt = LIGHTING[p.lighting] if p.lighting in LIGHTING else {}
        tuned = f", tuned: {', '.join(p.light)}" if getattr(p, "light", None) else ""
        rows.append(f"{p.scene}: {p.set} set, {p.lighting} light ({lt.get('key_k', '?')} K{tuned}), enters by {p.transition_in}")
        rows.append("   ".join(f"{c} {side}" for c, side in p.sides.items()) and
                    "   screen sides: " + ", ".join(f"{c} {side}" for c, side in p.sides.items()))
        for n, sh in enumerate(p.shots, 1):
            who = ", ".join(sh.who) or "-"
            acts = "; ".join(f"{k}: {'+'.join(v)}" for k, v in sh.acts.items())
            rows.append(f"  {n:>2}. {sh.camera:<16} {sh.lens:>3} mm  {sh.move:<8} {sh.seconds:>5.1f} s  on {who:<18}"
                        f" lines {','.join(sh.lines)}" + (f" {sh.part[0]:.0%}-{sh.part[1]:.0%}" if sh.part else "")
                        + (f"  [{acts}]" if acts else "") + f"  ({sh.reason})")
    return "\n".join(r for r in rows if r)
