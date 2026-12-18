"""Checking that nothing passes through anything, before filming or after it.

Blender poses every drawing of every shot exactly as filming does, and draws nothing: the engine's contact probe
(engine/clay/contacts.py) measures each drawing triangle against triangle, on the meshes as they are drawn. It finds a
body inside the set or a prop, two people inside each other, a body inside itself away from its joints, and a hand or
a foot whose path between two drawings runs through something solid.

    sastudio check my-film                  the planned shots, timed from the words: before anything is filmed
    sastudio check my-film --filmed         the shots of the last filming, exactly as they were filmed
    python tools/check_contacts.py my-film  the same, for maintainers (it checks the last filming)

A check that could not finish (Blender crashed, a shot raised an error) is a failure, never a pass.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

KINDS = {"set": "inside", "cast": "inside", "self": "inside", "between": "passed through", "dressing": "inside",
         "float": "held up by nothing above", "skate": "slid on"}


@dataclass
class ShotResult:
    label: str
    contacts: list = field(default_factory=list)
    drawings: int = 0
    error: str = ""
    notes: list = field(default_factory=list)
    camera: dict = field(default_factory=dict)     # where the camera stands as the shot starts, and every visible head

    @property
    def finished(self) -> bool:
        return not self.error


@dataclass
class Report:
    shots: list

    @property
    def contacts(self) -> list:
        return [dict(c, shot=s.label) for s in self.shots for c in s.contacts]

    @property
    def failed(self) -> list:
        return [s for s in self.shots if not s.finished]

    @property
    def drawings(self) -> int:
        return sum(s.drawings for s in self.shots)

    def exit_code(self) -> int:
        """0 clean, 1 something passes through something, 2 the check did not finish."""
        return 2 if self.failed else (1 if self.contacts else 0)


def said(c: dict) -> str:
    """One contact in words: who, which part, inside what, when (one unit of the set is 50 cm)."""
    shot = f"{c['shot']} " if c.get("shot") else ""
    cm = (c.get("depth") or 0) * 50
    if c.get("kind") == "float" and c.get("what") == "seat":
        return f"{shot}frame {c['frame']}: {c['actor']} sits {cm:.1f} cm above {c['other']}, held up by nothing (float)"
    if c.get("kind") == "float":
        return (f"{shot}frame {c['frame']}: {c['actor']}'s feet are {cm:.1f} cm above {c['other']} "
                f"and nothing else holds them up (float)")
    if c.get("kind") == "skate":
        return f"{shot}frame {c['frame']}: {c['actor']}'s {c['what']} slid {cm:.1f} cm on {c['other']} while standing on it (skate)"
    deep = f", {cm:.1f} cm deep" if c.get("depth") else ""
    where = KINDS.get(c.get("kind"), "inside")
    return (f"{shot}frame {c['frame']}: {c['actor']}'s {c['what']} {where} {c['other']} "
            f"({c['kind']}, {c['pairs']} crossing faces{deep})")


def summary(found: list, top: int = 14) -> list[tuple[int, str]]:
    """How often each kind of contact happened: [(count, words)], most first."""
    by: dict[str, int] = {}
    for c in found:
        k = f"{c['actor']}'s {c['what']} {KINDS.get(c['kind'], 'inside')} {c['other']} ({c['kind']})"
        by[k] = by.get(k, 0) + 1
    return sorted(((n, k) for k, n in by.items()), reverse=True)[:top]


def filmed_jobs(project, shots: str = "") -> list[tuple[str, dict]]:
    """The jobs of the last filming of a project (written next to each shot's frames when it was filmed)."""
    from .. import stopmotion as SM
    from ..errors import UnsafePathError
    from ..safepath import is_inside

    home = Path(project if isinstance(project, (str, Path)) else project.root)
    root = home / ".studio" / "work" / "clay"
    out = []
    for j in sorted(root.glob("*/job.json")):
        label = j.parent.name
        if label == "lines" or shots not in label:
            continue
        job = json.loads(j.read_text("utf-8"))
        # a job found in a project folder is data from that project, as much as its YAML: the rig is the project's
        # own, the font this package's, and a model must be a file inside the project
        if job.get("rig"):
            job["rig"] = str(home / ".studio" / "rig")
        if job.get("font"):
            job["font"] = str(SM._font())
        for c in job.get("cast") or []:
            if isinstance(c, dict) and c.get("model"):
                m = _native(str(c["model"]))
                if not is_inside(home, m):
                    raise UnsafePathError(f"{j} names a model outside the project: {c['model']}.",
                                          "Check the planned shots instead: sastudio check (without --filmed).")
                c["model"] = str(m)
        out.append((label, job))
    return out


def _native(p: str) -> Path:
    """A path as this system writes it: a job filmed by a Windows Blender under WSL holds C:\\ paths."""
    import shutil
    from pathlib import PureWindowsPath

    if os.name != "nt" and PureWindowsPath(p).drive and shutil.which("wslpath"):
        try:
            return Path(subprocess.run(["wslpath", "-u", p], capture_output=True, text=True, encoding="utf-8",
                                       check=True).stdout.strip())
        except (OSError, subprocess.CalledProcessError):
            pass
    return Path(p)


def voiced_jobs(project, lang: str, scene_ids=None, preset: str = "draft", shots: str = "", voices: str | None = None,
                log=print) -> list[tuple[str, dict]]:
    """Jobs for every shot of the film in `lang`, timed from its voices exactly as `sastudio film --lang` times them: a
    Hindi film's lines last as long as the Hindi takes, not the English words. The free voices are made (or reused from
    the cache) as filming would make them; a paid voice is never called (filming would need --live for it), and
    `voices` gives the whole cast one free voice, as `film --voices` does."""
    import json as _json

    from .. import build as B
    from .. import direction as D
    from .. import stopmotion as SM
    from ..render import clay
    from ..text.romanize import spoken_language

    project.enabled_scenes(scene_ids)
    speak = spoken_language(lang)
    raw, _ = B.resolve_voices(project, speak, scene_ids, fallback=None, log=log, override=voices)
    prepared = B.prepare_lines(raw, project.root / ".studio" / "work" / "lines", 2)
    plans = {p.scene: p for p in D.plan(project)}
    scenes = {s.id: s for s in project.scenes}
    out = []
    for tl in B.scene_timelines(project, lang, scene_ids, prepared):
        scene, plan = scenes[tl.id], plans[tl.id]
        spans = SM.spans_from_timeline(scene, tl)
        phonemes = {}
        for sp in spans:     # the mouths follow the sounds the voice reported, as in the film
            meta = raw[sp.line.id].with_suffix(".json") if sp.line.id in raw else None
            if meta is not None and meta.exists():
                marks = _json.loads(meta.read_text("utf-8")).get("phonemes")
                if marks:
                    phonemes[sp.line.id] = marks
        clay.build_rigs(project, ids=list(plan.sides), log=log)
        part = SM.scene_job(project, scene, plan, spans, speak, phonemes)
        by_line = {sp.line.id: sp for sp in spans}
        cues = SM.line_cues(part)
        for i, shot in enumerate(plan.shots):
            if SM.is_card(shot) or not any(lid in by_line for lid in shot.lines):
                continue
            frames = SM.shot_frames(shot, spans, cues)
            label = f"{plan.scene}_s{i + 1:02d}"
            if frames and shots in label:
                out.append((label, dict(SM.shot_job(part, shot, frames, preset), rig=str(clay.rig_dir(project)),
                                        font=str(SM._font()))))
    return out


def planned_jobs(project, scene_ids=None, preset: str = "draft", shots: str = "", log=print) -> list[tuple[str, dict]]:
    """Jobs for every planned shot, timed from the words (no voices needed): what filming would pose."""
    from .. import direction as D
    from .. import stopmotion as SM
    from ..render import clay

    out = []
    project.enabled_scenes(scene_ids)       # a name that is no scene is refused before anything is sculpted
    for plan in D.plan(project):
        if scene_ids and plan.scene not in scene_ids:
            continue
        scene = next(s for s in project.scenes if s.id == plan.scene)
        spans = SM.spans_estimated(project, scene)
        clay.build_rigs(project, ids=list(plan.sides), log=log)
        part = SM.scene_job(project, scene, plan, spans)
        cues = SM.line_cues(part)
        for i, shot in enumerate(plan.shots):
            if SM.is_card(shot):
                continue
            frames = SM.shot_frames(shot, spans, cues)
            if not frames:
                continue
            label = f"{plan.scene}_s{i + 1:02d}"
            if shots in label:
                out.append((label, dict(SM.shot_job(part, shot, frames, preset), rig=str(clay.rig_dir(project)), font=str(SM._font()))))
    return out


def run_check(label: str, job: dict, every: int = 1) -> ShotResult:
    """Pose every drawing of one shot's job in Blender and measure it; nothing is drawn."""
    from .. import stopmotion as SM
    from ..render import clay

    clay.require_engine()
    exe, wsl_win = SM.find_blender()
    conv = SM._winpath if wsl_win else str
    job = dict(job, mode="check", check_every=max(1, int(every)), device="CPU")
    for key in ("rig", "font"):
        if job.get(key):
            job[key] = conv(Path(job[key]))
    job["cast"] = [dict(c, model=conv(Path(c["model"]))) if c.get("model") else c for c in job.get("cast") or []]
    with tempfile.TemporaryDirectory(prefix="sas-check-") as tmp:
        jp = Path(tmp) / "job.json"
        jp.write_text(json.dumps(job), "utf-8")
        film = clay.ENGINE.joinpath("clay").joinpath("film.py")
        try:
            r = subprocess.run([exe, "-b", "--factory-startup", "-P", conv(Path(str(film))), "--", conv(jp)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=6 * 3600)
        except subprocess.TimeoutExpired:
            return ShotResult(label, error="Blender did not finish within six hours")
    out = r.stdout or ""
    res = ShotResult(label)
    for ln in out.splitlines():
        if ln.startswith("CONTACT "):
            try:
                res.contacts.append(json.loads(ln[8:]))
            except ValueError:
                res.error = f"an unreadable line from Blender: {ln[:120]}"
        elif ln.startswith("CHECKED "):
            res.drawings = int(ln.split()[1])
        elif ln.startswith("CAMERA "):
            try:
                res.camera = json.loads(ln[7:])
            except ValueError:
                res.error = f"an unreadable line from Blender: {ln[:120]}"
        elif ln.startswith("FILM ") and not ln.startswith(("FILM device", "FILM seat ", "FILM route")):
            res.notes.append(ln[5:])
    if r.returncode != 0 or not any(ln.startswith("CHECKED ") for ln in out.splitlines()):
        tail = "\n    ".join((out + (r.stderr or "")).strip().splitlines()[-12:])
        res.error = res.error or f"Blender stopped before the check was done (exit {r.returncode}):\n    {tail}"
    return res


def check(jobs: list[tuple[str, dict]], every: int = 1, workers: int = 2, log=print) -> Report:
    """Check every job, a few Blenders at a time (each one needs about a gigabyte of memory)."""
    from .. import stopmotion as SM

    if jobs:
        SM.require_blender(drawing=False)     # posing needs Blender 4.2 and Cycles; nothing is drawn, so no denoiser
    workers = max(1, min(int(workers or 1), os.cpu_count() or 1))
    results = []
    with ThreadPoolExecutor(workers) as ex:
        for res in ex.map(lambda lj: run_check(lj[0], lj[1], every), jobs):
            results.append(res)
            if res.error:
                log(f"  {res.label}: did not finish ({res.error.splitlines()[0]})")
            else:
                log(f"  {res.label}: {res.drawings} drawings, {len(res.contacts)} contact(s)")
    return Report(results)
