"""The clay sets themselves, built in Blender: room to use the furniture they hold. Skipped where Blender is absent."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from sastudio import setmarks

pytestmark = pytest.mark.blender

ENGINE = Path(__file__).resolve().parents[1] / "src" / "sastudio" / "engine" / "clay"


def _chairs(set_name: str, tmp: Path) -> list[dict]:
    """Every chair at a seat mark of a set, as the engine measures it before anybody uses it (film.py, mode chairs)."""
    from sastudio import stopmotion as SM

    try:
        exe = SM.find_blender()[0]
    except Exception:
        pytest.skip("Blender is not installed")
    job = dict(mode="chairs", rig=str(tmp), width=64, height=64, samples=1, fps=24, frames=[0], device="CPU",
               set=dict(name=set_name), lighting={}, cast=[], lines=[], keys=[], door=[], camera=dict(shot="wide"))
    p = tmp / f"{set_name}.json"
    p.write_text(json.dumps(job), "utf-8")
    out = subprocess.run([exe, "-b", "--factory-startup", "-P", str(ENGINE / "film.py"), "--", str(p)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    assert "CHAIRS done" in out.stdout, out.stdout[-2000:] + out.stderr[-2000:]
    return [json.loads(ln[6:]) for ln in out.stdout.splitlines() if ln.startswith("CHAIR ")]


def test_every_chair_in_every_set_has_room_to_be_pushed_back_and_stood_at(tmp_path):
    """Before 0.4.0 the office's cabinet stood where the second desk's chair is pushed back, and the classroom's chairs
    met the wall and the row of desks behind them: whoever sat there got up with a leg in the seat. Filming only caught
    it for a seat somebody used. Every chair at a seat mark of every set is measured here, as the film measures it (#40)."""
    found, short = {}, []
    for name, marks in setmarks.marks().items():
        for ch in _chairs(name, tmp_path):
            assert ch["mark"] in marks and marks[ch["mark"]]["seat"], (name, ch)
            found.setdefault(name, []).append(ch["mark"])
            if ch["room"] < ch["needs"] - 1e-3:
                short.append(f"{name}: {ch['note']}")
    assert not short, "\n".join(short)
    # the chairs are found at all: an empty list would pass the check above
    assert {"desk", "desk_2"} <= set(found["office"]) and len(found["cafe"]) == 4 and len(found["meeting_room"]) == 3
    assert {"teacher_desk", "front_desk_left", "front_desk_right"} <= set(found["classroom"])
    assert sum(len(v) for v in found.values()) >= 13
