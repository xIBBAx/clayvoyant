"""Command line: `sastudio <command>`. Run `sastudio --help`."""

from __future__ import annotations

import argparse
import errno
import json
import re
import shutil
import sys
from importlib import resources
from pathlib import Path

from . import __version__
from .errors import StudioError
from .safepath import atomic_write_text
from .voices.registry import FREE_PROVIDERS

TEMPLATES = ("starter", "short", "education", "india")


def _scenes(arg: str | None) -> list[str] | None:
    return [s.strip() for s in arg.split(",") if s.strip()] if arg else None


def _load(path: str):
    from .project import load_project
    from .voices.registry import set_provider_configs

    p = load_project(path)
    set_provider_configs(p.provider_defaults())
    return p


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _init_options(a) -> dict:
    """Check every `init` option before anything is created, so a typo never leaves a half-made folder."""
    from .render import figures

    out: dict = {}
    for flag, value, limit in (("--org", a.org, 80), ("--short-name", a.short_name, 30)):
        if value is not None:
            value = value.strip()
            if not value or len(value) > limit or any(ord(c) < 32 for c in value) or any(c in value for c in "{}"):
                raise StudioError(f"{flag} must be 1-{limit} characters on one line, without braces.")
            out[flag] = value
    if a.email is not None:
        if not EMAIL_RE.match(a.email) or len(a.email) > 254:
            raise StudioError(f"--email '{a.email}' is not an email address.", "Use the address people should report to.")
        out["--email"] = a.email
    if a.report_url is not None:
        if not re.match(r"^https://[^\s]+$", a.report_url) or len(a.report_url) > 300:
            raise StudioError("--report-url must be an https:// address without spaces.")
        out["--report-url"] = a.report_url
    if a.style is not None:
        code = figures.STYLE_ALIASES.get(a.style.lower())
        if code is None:
            raise StudioError(f"Unknown style '{a.style}'.", "Use v1 (sketch), v2 (flat), v3 (cutout) or v4 (clay).")
        out["--style"] = code
    if a.logo is not None:
        from PIL import Image

        from .render.style import IMAGE_FORMATS

        logo = Path(a.logo)
        try:
            with Image.open(logo, formats=IMAGE_FORMATS) as im:
                im.load()
                out["--logo"] = im.convert("RGBA")
        except (OSError, ValueError) as e:
            raise StudioError(f"--logo {logo} is not a readable image ({e}).", "Use a PNG, JPEG or WebP file.") from None
    return out


def _yaml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)  # a JSON string is a valid YAML double-quoted string


def _short_name(org: str) -> str:
    if len(org) <= 18:
        return org
    words = [w.strip(",.") for w in org.split() if w.lower() not in ("the", "a")]
    return (words[0] if words else org)[:30]


def cmd_init(a) -> int:
    dest = Path(a.folder)
    if dest.exists() and any(dest.iterdir()):
        raise StudioError(f"{dest} already exists and is not empty.", "Choose a new folder name.")
    if a.template not in TEMPLATES:
        raise StudioError(f"Unknown template '{a.template}'.", f"Templates: {', '.join(TEMPLATES)}")
    opts = _init_options(a)
    skip = shutil.ignore_patterns("__pycache__", "__init__.py")
    # A template with its own scenes stands alone; any other shares the starter's scenes and artwork and only
    # overrides studio.yaml.
    own = resources.files("sastudio.templates").joinpath(a.template).joinpath("scenes").is_dir()
    for name in dict.fromkeys(([] if own else ["starter"]) + [a.template]):
        with resources.as_file(resources.files("sastudio.templates").joinpath(name)) as s:
            shutil.copytree(s, dest, dirs_exist_ok=True, ignore=skip)
    if opts:
        yml = dest / "studio.yaml"
        text = yml.read_text("utf-8")
        fields = {"name": opts.get("--org"), "short_name": opts.get("--short-name"),
                  "security_email": opts.get("--email"), "reporting_url": opts.get("--report-url")}
        if fields["name"] and not fields["short_name"]:
            fields["short_name"] = _short_name(fields["name"])
        for key, value in fields.items():
            if value is not None:
                # replace only the value: the comments that explain each line stay
                text, n = re.subn(rf'^  {key}: "[^"\n]*"', lambda _m, k=key, v=value: f"  {k}: {_yaml_str(v)}",
                                  text, count=1, flags=re.M)
                if n != 1:
                    raise StudioError(f"The {a.template} template has no organization.{key} line to set.")
        if "--style" in opts:
            text, n = re.subn(r"^  # character_style: v2 [^\n]*$", f"  character_style: {opts['--style']}", text,
                              count=1, flags=re.M)
            if n != 1:
                raise StudioError(f"The {a.template} template has no character_style line to set.")
        if "--logo" in opts and not re.search(r"^  logo: ", text, flags=re.M):
            # a template without a logo line gets one, under the organisation's reporting address
            text, n = re.subn(r'^(  reporting_url: [^\n]*\n)', r'\1  logo: assets/logo.png\n', text, count=1, flags=re.M)
            if n != 1:
                raise StudioError(f"The {a.template} template has no organization.reporting_url line to put a logo under.")
        atomic_write_text(yml, text)
        if "--logo" in opts:
            (dest / "assets").mkdir(exist_ok=True)
            opts["--logo"].save(dest / "assets" / "logo.png")
    print(f"Created {dest}.")
    from .project import load_project, placeholder_contacts

    p = load_project(dest)
    for found in placeholder_contacts(p):
        print(f"  Still a placeholder: {found}. Set it with --email / --report-url, or in studio.yaml,"
              " before a final render.")
    print(f"Next:\n  sastudio validate {dest}\n  sastudio characters {dest} --sheet {dest / 'cast.png'}\n"
          f"  sastudio render {dest} --preset draft")
    return 0


def cmd_direct(a) -> int:
    """Print the shot list: how each scene will be filmed, before anything is rendered."""
    from . import direction

    p = _load(a.project)
    problems = direction.validate(p)
    for pr in problems:
        print(f"[{pr.level}] {pr.where}: {pr.message}" + (f"\n    {pr.hint}" if pr.hint else ""))
    if any(pr.level == "error" for pr in problems):
        return 2
    plans = direction.plan(p)
    if a.scenes:
        keep = {sc.id for sc in p.enabled_scenes(_scenes(a.scenes))}     # a name that is no scene is refused
        plans = [x for x in plans if x.scene in keep]
    if a.json:
        from dataclasses import asdict

        print(json.dumps([asdict(x) for x in plans], indent=1, ensure_ascii=False))
    else:
        print(direction.describe(plans))
        print(f"\n{sum(len(x.shots) for x in plans)} shot(s) in {len(plans)} scene(s). Change any of them in the "
              "scene's `direction:` block (docs/DIRECTION.md).")
    return 0


def cmd_motion(a) -> int:
    """Film a scene (or one shot) in clay without voices: a quick look at the direction."""
    from . import stopmotion

    p = _load(a.project)
    preset = a.preset or "draft"
    if preset not in stopmotion.PRESETS:
        raise StudioError(f"Unknown preset '{preset}'.", f"Use one of {', '.join(stopmotion.PRESETS)}.")
    name = f"{a.scene}_shot{a.shot}_{preset}.mp4" if a.shot else f"{a.scene}_{preset}.mp4"
    out = Path(a.out) if a.out else p.root / "build" / "motion" / name
    if a.out and out.suffix.lower() != ".mp4":
        out = out / name     # --out names a folder: the clip goes inside it under its usual name
    print("A silent preview, timed from the words. For the finished film with voices: sastudio film <project>")
    if a.shot:
        stopmotion.render_shot(p, a.scene, a.shot - 1, preset, out)
    else:
        stopmotion.render_scene(p, a.scene, preset, out)
    return 0


def cmd_film(a) -> int:
    """The whole film in clay stop motion: voices, sculpted characters, sets, cameras, subtitles, one command."""
    from .build import build

    p = _load(a.project)
    if a.allow_intersections:
        import os

        os.environ["SASTUDIO_ALLOW_INTERSECTIONS"] = "1"
    res = build(p, language=a.lang, scene_ids=_scenes(a.scenes), preset=a.preset, fallback=a.voice_fallback,
                burn=True if a.burn_subtitles else None, jobs=a.jobs, renderer="clay",
                allow_placeholder_contacts=a.allow_placeholder_contacts, voices=a.voices)
    for w in res.warnings:
        print(f"warning: {w}")
    print(json.dumps({"video": str(res.video), "srt": str(res.srt), "vtt": str(res.vtt),
                      "transcript": str(res.transcript), "rendered": res.rendered, "reused": res.reused}, indent=1))
    return 0


def cmd_check(a) -> int:
    """Pose every drawing of the clay shots and measure what passes through what, drawing nothing."""
    from .stopmotion import check as C

    p = _load(a.project)
    scenes = _scenes(a.scenes)
    if a.filmed:
        jobs = [(lb, j) for lb, j in C.filmed_jobs(p, a.shots or "") if not lb.endswith("_silent")
                and (not scenes or any(lb.startswith(sc + "_") for sc in scenes))]
    elif a.lang:
        if a.lang not in p.languages:
            raise StudioError(f"This project has no {a.lang} text.", f"Languages: {', '.join(p.languages)}.")
        if a.voices and a.voices not in FREE_PROVIDERS:
            raise StudioError(f"--voices {a.voices} is not a free provider.", f"Choose from {', '.join(FREE_PROVIDERS)}.")
        jobs = C.voiced_jobs(p, a.lang, scene_ids=scenes, shots=a.shots or "", voices=a.voices)
    else:
        jobs = C.planned_jobs(p, scene_ids=scenes, shots=a.shots or "")
    if not jobs:
        raise StudioError(f"No clay shots to check in {p.root}.", "Film it first (sastudio film), or leave out --filmed.")
    print(f"Checking {len(jobs)} shot(s): every drawing posed as filming would, nothing drawn...")
    rep = C.check(jobs, every=a.every, workers=a.jobs)
    for c in rep.contacts[:60]:
        print("  " + C.said(c))
    if len(rep.contacts) > 60:
        print(f"  ... and {len(rep.contacts) - 60} more")
    from .stopmotion import chair_note

    for n in dict.fromkeys(n for s_ in rep.shots for n in s_.notes if chair_note(n)):
        print("  note: " + n)
    for s_ in rep.failed:
        print(f"  {s_.label} could not be checked: {s_.error}")
    print(f"{rep.drawings} drawings checked: {len(rep.contacts)} contact(s)" + (f", {len(rep.failed)} shot(s) unchecked" if rep.failed else ""))
    if rep.contacts:
        print("Move someone (direction.blocking), change a gesture, or give the people more room; "
              "docs/CLAY_MOTION.md#nothing-passes-through-anything says what the engine handles by itself.")
    return rep.exit_code()


def cmd_model(a) -> int:
    """Bring a 3D model in (inspect, import) or take one of the cast out (export)."""
    from . import models

    if a.action == "inspect":
        print(models.describe(models.inspect(a.target)))
        return 0
    if a.action == "import":
        if not a.file or not a.character:
            raise StudioError("Usage: sastudio model import <project> <file> --as <character id> --license \"...\"")
        p = _load(a.target)
        dest, info = models.import_model(p.root, a.file, a.character, a.license or "", a.yaw)
        print(models.describe(info))
        print(f"Copied to {dest.relative_to(p.root)} and set as {a.character}'s model in studio.yaml.")
        if not a.no_portrait:
            from . import stopmotion

            try:
                png = stopmotion.render_portrait(_load(a.target), a.character)
                rel = png.relative_to(p.root).as_posix()
                yml = p.root / "studio.yaml"
                yml.write_text(models._set_look(yml.read_text("utf-8"), a.character, {"portrait": rel}), "utf-8")
                print(f"Portrait for the cards styles: {rel}")
            except StudioError as e:
                print(f"No portrait made ({e.message}). The model is still used by `sastudio film`.")
        print(f"Film it: sastudio film {a.target}")
        return 0
    if a.action == "export":
        if not a.character or not a.out:
            raise StudioError("Usage: sastudio model export <project> --as <character id> --out <file.glb|.fbx|.obj|.blend>")
        from . import stopmotion

        out = stopmotion.export_character(_load(a.target), a.character, Path(a.out))
        print(f"Wrote {out}")
        return 0
    raise StudioError(f"Unknown action '{a.action}'.", "Use inspect, import or export.")


def cmd_doctor(a) -> int:
    from .doctor import format_checks, run_checks

    checks = run_checks(Path(a.project) if a.project else None)
    print(f"Clayvoyant {__version__}, clay engine Sultan")
    print(format_checks(checks))
    return 1 if any(c.status == "fail" for c in checks) else 0


def cmd_validate(a) -> int:
    from .project import validate

    p = _load(a.project)
    issues = validate(p, only=_scenes(a.scenes))
    for i in issues:
        print(i)
    errs = sum(1 for i in issues if i.level == "error")
    warns = len(issues) - errs
    from .project import placeholder_contacts

    for found in placeholder_contacts(p):
        print(f"[note] {found}: a placeholder nobody receives. Replace it before a final render; "
              "`render --preset final` refuses it.")
    print(f"{errs} error(s), {warns} warning(s) in {len(p.enabled_scenes(_scenes(a.scenes)))} scene(s), "
          f"{len(p.characters)} character(s), languages {', '.join(p.languages)}.")
    return 2 if errs or (a.strict and warns) else 0


def cmd_scenes(a) -> int:
    p = _load(a.project)
    for s in p.scenes:
        speak = sum(1 for ln in s.lines if not ln.is_card)
        req = f" requires {', '.join(s.requires)}" if s.requires else ""
        print(f"{'on ' if s.enabled else 'off'}  {s.id:<22} {speak:>3} lines  {s.title}{req}")
    return 0


def cmd_brief(a) -> int:
    from .brief import brief

    if not 1 <= a.scenes <= 12:
        raise StudioError("--scenes must be between 1 and 12.")
    if not 10 <= a.seconds <= 180:
        raise StudioError("--seconds must be between 10 and 180.")
    text = brief(_load(a.project), a.idea, a.scenes, a.seconds)
    if a.out:
        atomic_write_text(Path(a.out), text)
        print(f"Wrote {a.out}. Paste it into the chat assistant you use, save what it returns under "
              f"{Path(a.project) / 'scenes'}, then: sastudio validate {a.project}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_share(a) -> int:
    from .share import share

    p = _load(a.project)
    if not 1 <= a.max_mb <= 500:
        raise StudioError("--max-mb must be between 1 and 500.")
    if a.each and a.scenes:
        raise StudioError("Use --each or --scenes, not both.")
    # one clip per scene (a minute is what people forward), the scenes asked for, or the whole film
    groups = [[s.id] for s in p.scenes if s.enabled] if a.each else [_scenes(a.scenes)]
    for lang in ([a.lang] if a.lang else p.languages):
        for ids in groups:
            share(p, lang, a.max_mb, a.jobs, scene_ids=ids)
    return 0


def cmd_posters(a) -> int:
    from .posters import make

    p = _load(a.project)
    for lang in ([a.lang] if a.lang else p.languages):
        files = make(p, lang, a.size, Path(a.out) / lang if a.out else None)
        if not files:
            print(f"[{lang}] no scene has a headline or a key point to put on a poster.")
            continue
        print(f"[{lang}] {len(files) - 1} poster(s) and one PDF in {files[0].parent}")
    return 0


def cmd_lesson(a) -> int:
    from .lesson import make

    p = _load(a.project)
    for path in make(p, a.lang, Path(a.out) if a.out else None):
        films = sorted(path.parent.glob(f"*.{path.name.split('.')[-3]}.mp4")) if path.name.count(".") >= 3 else []
        film = f"; the film beside it: {films[0].stat().st_size / 1e6:.1f} MB" if films else ""
        print(f"{path}  {path.stat().st_size / 1e3:.0f} KB{film}")
    return 0


def cmd_characters(a) -> int:
    p = _load(a.project)
    used: dict[str, list[str]] = {}
    for s in p.scenes:
        for ln in s.lines:
            if ln.who and s.id not in used.setdefault(ln.who, []):
                used[ln.who].append(s.id)
    for cid, c in p.characters.items():
        print(f"{cid:<14} {c.name:<18} {c.role}")
        for lang in p.languages:
            v = c.voice_for(lang, p.provider_defaults())
            who = v.speaker or v.voice_id or "-"
            print(f"    {lang}: {v.provider} {v.model or ''} {who}")
        print(f"    scenes: {', '.join(used.get(cid, [])) or '(none)'}")
        print(f"    style: {_style_of(p, c)}")
    if getattr(a, "sheet", None):
        from .build import cast_sheet

        styles = [x.strip() for x in (a.styles or "v1,v2,v3,v4").split(",") if x.strip()]
        out = Path(a.sheet)
        if out.suffix.lower() != ".png":
            raise StudioError("The sheet is written as a PNG image.", "Give a file name ending in .png.")
        im = cast_sheet(p, styles)
        out.parent.mkdir(parents=True, exist_ok=True)
        im.save(out, optimize=True)
        print(f"Cast sheet: {out} ({im.width}x{im.height}, styles {', '.join(styles)})")
    return 0


def _style_of(p, c) -> str:
    from .render import figures

    look = c.look or {}
    code = figures.style_code(look.get("style") or p.render_cfg.get("character_style"))
    if code == "v4" and not look.get("portrait") and look.get("design"):
        code = "v2"
    drawable = look.get("design") or look.get("preset") in figures.BUILTIN_DESIGNS
    if code in figures.DRAWN_STYLES and not drawable:
        return f"{code} requested, but there is no look.design or bundled preset to draw; the portrait is used"
    return f"{code} {figures.STYLES[code]}" + (" (drawn, animated)" if code in figures.DRAWN_STYLES else " (portrait)")


def cmd_script(a) -> int:
    """Print every line as viewers will read it and as the voice will say it."""
    from .voices.engine import build_plan

    p = _load(a.project)
    lang = a.lang or p.language
    plan = {it.utt.line_id: it for it in build_plan(p, [lang], _scenes(a.scenes)).items}
    for s in p.enabled_scenes(_scenes(a.scenes)):
        print(f"\n== {s.id}: {p.display(s.field_for('title', lang, p.language), lang)}")
        for ln in s.lines:
            tmpl = ln.template_for(lang, p.language, p.fallback)
            if ln.is_card:
                print(f"  [card] {p.display(tmpl, lang)}")
                continue
            name = p.characters[ln.who].text_view().form("name", lang)
            print(f"  {name}: {p.display(tmpl, lang)}")
            it = plan.get(ln.id)
            if it and it.req.text != p.display(tmpl, lang):
                print(f"      says ({it.req.provider}): {it.req.text}")
            for adv in (it.advice if it else []):
                print(f"      note: {adv}")
    return 0


def _print_plan(p, plan) -> None:
    summ = plan.summary()
    for prov, info in summ.items():
        cost = "free" if prov in FREE_PROVIDERS else f"{info['characters']:,} characters"
        print(f"{prov}: {info['lines']} lines, {info['cached']} cached, {info['to_generate']} to generate, {cost}")
        if prov in ("kokoro", "indic-tiny"):
            speakers: dict[tuple[str, str], set[str]] = {}
            for it in plan.items:
                if it.req.provider == prov:
                    f = it.req.fields
                    speakers.setdefault((it.utt.language, f["accent"]), set()).add(f["voice"])
            for (lang, accent), names in sorted(speakers.items()):
                label = lang if lang == accent else f"{lang} read as {accent}"
                print(f"  {label}: {', '.join(sorted(names))}")
    rows = plan.cost(p.voices_cfg.get("prices") or {})
    for r in rows:
        if r["provider"] in FREE_PROVIDERS:
            continue
        if "estimate" in r:
            print(f"  {r['provider']} {r['model']}: {r['characters']:,} chars ~ {r['estimate']} {r['currency']} "
                  f"(your price table, checked {r['price_checked']}; providers can change prices)")
        else:
            print(f"  {r['provider']} {r['model']}: {r['characters']:,} chars (no price in voices.prices; "
                  f"see your provider's pricing page)")


def cmd_voices(a) -> int:
    from .voices.engine import build_plan, generate

    if a.voices and a.action not in ("plan", "generate"):
        raise StudioError("--voices applies only to voices plan and voices generate.")
    if a.action == "install":
        if a.project == "indic-tiny":
            from .voices import indic_tiny

            print("Indic Tiny TTS: free Indian English, two voices, on this computer (model weights: CC BY 4.0, by "
                  "Sulabh Katiyar).")
            d = indic_tiny.install()
            print(f"Ready in {d}. Give a character  voice: {{ provider: indic-tiny }}  or try it on the whole cast with "
                  "--voices indic-tiny.")
            return 0
        if a.project != "kokoro":
            raise StudioError(f"Nothing to install for '{a.project}'.",
                              "Use: sastudio voices install kokoro, or: sastudio voices install indic-tiny")
        from .voices import kokoro

        print("Kokoro-82M: a free neural voice that runs on this computer (model weights: Apache-2.0).")
        d = kokoro.install()
        print(f"Ready in {d}. Give a character  voice: {{ provider: kokoro }}  or render with --voice-fallback kokoro.")
        return 0
    p = _load(a.project)
    if a.voices and a.lang and a.lang not in p.languages:
        raise StudioError(f"This project has no {a.lang} text.", f"Languages: {', '.join(p.languages)}.")
    langs = [a.lang] if a.lang else p.languages
    plan = build_plan(p, langs, _scenes(a.scenes), fallback_provider=a.voices)
    if a.action == "plan":
        _print_plan(p, plan)
        return 0
    if a.action == "generate":
        _print_plan(p, plan)
        if not a.live:
            print("Free voices are made now; nothing paid is requested. Add --live to call paid providers.")
        rep = generate(p, plan, live=a.live, max_characters=a.max_characters, max_requests=a.max_requests)
        print(f"generated {rep.generated}, reused {rep.reused}, paid lines waiting {rep.skipped_paid}, "
              f"billable characters sent {rep.characters_billed:,}, requests {rep.requests}")
        return 0
    if a.action == "lexicon":
        from .voices.lexicon import export

        out = Path(a.out)
        export(p, a.format, out)
        print(f"Wrote {out}")
        return 0
    return 2


def cmd_sounds(a) -> int:
    from .sound import ambience, events, packs

    if a.action == "list":
        print("Placed from what happens on screen (clay films):  " + ", ".join(events.ENGINE_KINDS))
        print("Asked for by a scene (direction.sound.cues):      " + ", ".join(k for k in events.CUE_KINDS if k != "file")
              + ", or a sound file of your own")
        print("The air of a place (direction.sound.ambience):    " + ", ".join(ambience.BEDS))
        have = packs.installed()
        for name, spec in packs.PACKS.items():
            state = f"installed in {have[name]}" if name in have else f"not installed: sastudio sounds install {name}"
            print(f"Pack '{name}': {spec['title']} ({state})")
        return 0
    if a.action == "install":
        name = a.name or "kenney"
        print(f"Downloading the '{name}' sound pack (checked against its pinned SHA-256; its licence is kept with it).")
        d = packs.install(name)
        print(f"Ready in {d}. Use it in a project:  sound: {{ library: {name} }}")
        return 0
    if a.action == "preview":
        import numpy as np

        from .sound import dsp, master
        from .sound.events import Event
        from .sound.kit import Kit

        if not a.name or a.name not in events.KINDS or a.name == "file":
            raise StudioError(f"Say which sound: one of {', '.join(k for k in events.KINDS if k != 'file')}.",
                              "For example: sastudio sounds preview footstep --surface tile")
        lib = [packs.installed()[a.pack]] if a.pack else []
        kit = Kit(lib)
        n = max(1, a.count)
        parts = []
        for i in range(n):
            e = Event(kind=a.name, t=i * .6, scene="preview", who="you", surface=a.surface, duration=a.seconds,
                      params={"soft": .055 if a.surface == "sofa" else 0.0})
            x, src = kit.clip(e)
            parts.append((i * .6, x))
        out = np.zeros(dsp.samples(max(t + len(x) / dsp.RATE for t, x in parts) + .3))
        for t, x in parts:
            j = dsp.samples(t)
            out[j:j + len(x)] += x[: len(out) - j]
        path = Path(a.out or f"{a.name}.wav")
        master.write_wav(path, dsp.to_stereo(out * .5))
        print(f"Wrote {path} ({src})")
        return 0
    return 2


def cmd_credentials(a) -> int:
    from .voices.engine import credentials, redact

    root = Path(a.project) if a.project else Path.cwd()
    env = credentials(root)
    for k in ("SARVAM_API_KEY", "ELEVENLABS_API_KEY"):
        print(f"{k}: {redact(env.get(k))}")
    print("Keys are only read from the environment or a .env file; they are never written to project files, "
          "caches, logs or manifests. This check makes no network request.")
    return 0


def cmd_render(a) -> int:
    from .build import build

    p = _load(a.project)
    res = build(p, language=a.lang, scene_ids=_scenes(a.scenes), preset=a.preset, fallback=a.voice_fallback,
                burn=True if a.burn_subtitles else None, jobs=a.jobs, renderer=a.renderer,
                allow_placeholder_contacts=a.allow_placeholder_contacts, voices=a.voices)
    for w in res.warnings:
        print(f"warning: {w}")
    print(json.dumps({"video": str(res.video), "srt": str(res.srt), "vtt": str(res.vtt),
                      "transcript": str(res.transcript), "rendered": res.rendered, "reused": res.reused}, indent=1))
    return 0


def cmd_clay(a) -> int:
    from .render import clay

    p = _load(a.project)
    if a.action == "build":
        print(f"Rigs: {clay.build_rigs(p, jobs=a.jobs)}")
    else:
        made = clay.render_portraits(p, force=a.force)
        print(f"{len(made)} portrait(s) written to assets/characters/")
    return 0


def cmd_clean(a) -> int:
    from .build import clean

    p = _load(a.project)
    if a.shots or a.all:
        import shutil

        from . import stopmotion

        stale = stopmotion.stale_shots(p, everything=a.all)
        total = sum(n for _, n, _ in stale)
        for d, n, why in stale:
            print(f"  {d.name:52} {n / 1e6:9.1f} MB  {why}")
        if not stale:
            print("No cached shots to remove.")
            return 0
        if not a.yes:
            print(f"Would free {total / 1e9:.2f} GB in {len(stale)} shot folder(s). Nothing was deleted: "
                  "run again with --yes to delete them.")
            return 0
        from .safepath import confined

        for d, _, _ in stale:
            shutil.rmtree(confined(p.root, d, what="filmed shot"))
        print(f"Freed {total / 1e9:.2f} GB: removed {len(stale)} cached shot(s).")
        return 0
    clean(p)
    print("Removed scene videos and work files (.studio/work). Kept: finished films in the output folder, "
          "the voice cache and the filmed clay shots (see --shots).")
    return 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="sastudio", description="Clay stop-motion films, written as plain text.")
    ap.add_argument("--version", action="version", version=f"Clayvoyant {__version__}, clay engine Sultan")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create a new project from a template")
    s.add_argument("folder")
    s.add_argument("--template", default="starter", choices=TEMPLATES)
    s.add_argument("--org", help="your organisation's name, as shown and spoken")
    s.add_argument("--short-name", help="a short form of the name (default: taken from --org)")
    s.add_argument("--email", help="where people report incidents, e.g. security@your-org.in")
    s.add_argument("--report-url", help="an https:// form or portal for reports (optional)")
    s.add_argument("--style", help="character style: v1 sketch, v2 flat, v3 cutout, v4 clay (default)")
    s.add_argument("--logo", help="your logo (PNG or JPEG); saved as assets/logo.png")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("doctor", help="check your computer for everything needed")
    s.add_argument("project", nargs="?")
    s.set_defaults(fn=cmd_doctor)

    for name, fn, hlp in (("validate", cmd_validate, "check a project for mistakes"),
                          ("scenes", cmd_scenes, "list scenes"), ("characters", cmd_characters, "list characters and voices")):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("project")
        if name == "validate":
            s.add_argument("--scenes")
            s.add_argument("--strict", action="store_true", help="treat warnings as errors")
        if name == "characters":
            s.add_argument("--sheet", metavar="FILE.png", help="draw the cast in every style into one image")
            s.add_argument("--styles", metavar="v1,v2,v3,v4", help="which styles the sheet shows (default: all four)")
        s.set_defaults(fn=fn)

    s = sub.add_parser("brief", help="print a writing brief for a person or a chat assistant: the cast, the places, "
                                     "the acting and the format of a scene")
    s.add_argument("project")
    s.add_argument("idea", nargs="?", help="what the film is about, in a sentence or two")
    s.add_argument("--scenes", type=int, default=2, help="how many scenes to ask for (default 2)")
    s.add_argument("--seconds", type=int, default=40, help="about how long each scene runs (default 40)")
    s.add_argument("--out", metavar="FILE.md", help="write the brief to a file instead of printing it")
    s.set_defaults(fn=cmd_brief)

    s = sub.add_parser("share", help="the film laid out for a phone held upright, with large captions, small enough "
                                     "to forward; and a copy without subtitles in the picture")
    s.add_argument("project")
    s.add_argument("--lang", help="one language (default: every language of the project)")
    s.add_argument("--max-mb", type=float, default=15.0, help="the largest the phone film may be (default 15 MB)")
    s.add_argument("--jobs", type=int, help="scenes assembled at once (default: half the processor's threads, up to 6)")
    s.add_argument("--scenes", help="only these scenes, comma-separated (no opening or closing card)")
    s.add_argument("--each", action="store_true", help="one clip per scene instead of one film")
    s.set_defaults(fn=cmd_share)

    s = sub.add_parser("posters", help="print each scene's lesson as a poster (A4 or Letter PNG, and a PDF) for a "
                                       "notice board or a phone")
    s.add_argument("project")
    s.add_argument("--lang", help="one language (default: every language of the project)")
    s.add_argument("--size", choices=("a4", "letter"), default="a4")
    s.add_argument("--out", metavar="FOLDER", help="where to write them (default: build/<lang>/posters)")
    s.set_defaults(fn=cmd_posters)

    s = sub.add_parser("lesson", help="the script as one accessible web page per language: every line with its speaker, "
                                      "each key point and where to report, for screen readers, large text and print")
    s.add_argument("project")
    s.add_argument("--lang", help="one language (default: every language of the project)")
    s.add_argument("--out", metavar="FOLDER", help="write every language into this folder (default: build/<lang>, beside the film)")
    s.set_defaults(fn=cmd_lesson)

    s = sub.add_parser("direct", help="print the shot list: cameras, lighting, gestures and transitions per scene")
    s.add_argument("project")
    s.add_argument("--scenes")
    s.add_argument("--json", action="store_true", help="the plan as JSON, for tools")
    s.set_defaults(fn=cmd_direct)

    s = sub.add_parser("model", help="3D models: inspect a file, import it as a character, or export one")
    s.add_argument("action", choices=["inspect", "import", "export"])
    s.add_argument("target", help="a model file (inspect) or a project folder (import, export)")
    s.add_argument("file", nargs="?", help="the model to import (.glb, .gltf, .fbx, .obj)")
    s.add_argument("--as", dest="character", help="the character id it becomes or comes from")
    s.add_argument("--license", help="the licence you have for the model (required to import)")
    s.add_argument("--yaw", type=float, help="turn the model by this many degrees if it faces the wrong way")
    s.add_argument("--no-portrait", action="store_true", help="don't render a portrait for the cards styles")
    s.add_argument("--out", help="where to write the export (.glb, .fbx, .obj or .blend)")
    s.set_defaults(fn=cmd_model)

    s = sub.add_parser("film", help="make the film in clay stop motion (needs Blender): voices, sets, cameras, subtitles")
    s.add_argument("project")
    s.add_argument("--scenes", help="comma-separated scene ids")
    s.add_argument("--lang")
    s.add_argument("--preset", choices=["draft", "preview", "final"], help="960x540, 1280x720 or 1920x1080")
    s.add_argument("--voice-fallback", choices=["offline", "kokoro"],
                   help="for lines with no generated audio yet: kokoro (free neural voice) or offline (placeholder)")
    s.add_argument("--voices", choices=FREE_PROVIDERS,
                   help="one free voice provider for the whole cast in this render, whatever the project says")
    s.add_argument("--burn-subtitles", action="store_true")
    s.add_argument("--allow-placeholder-contacts", action="store_true",
                   help="render a final film that still shows placeholder reporting contacts")
    s.add_argument("--allow-intersections", action="store_true",
                   help="film a shot even when a body would pass through something (listed in the log and in the shot's "
                        "contacts.json); without it such a shot is not filmed")
    s.add_argument("--jobs", type=int)
    s.set_defaults(fn=cmd_film)

    s = sub.add_parser("check", help="clay: pose every drawing and check that nothing passes through anything (draws nothing)")
    s.add_argument("project")
    s.add_argument("--scenes", help="comma-separated scene ids")
    s.add_argument("--shots", help="only shots whose name contains this")
    s.add_argument("--filmed", action="store_true", help="check the shots of the last filming instead of the plan")
    s.add_argument("--every", type=int, default=1,
                   help="measure every Nth drawing (default: every one, as filming does; above 1, a step taken between "
                        "two measured drawings can read as a foot sliding)")
    s.add_argument("--jobs", type=int, default=2, help="Blenders at once (default 2)")
    s.add_argument("--lang", help="time every shot from this language's voices, as `film --lang` will (free voices are "
                                  "made or reused; nothing paid is called). Without it, shots are timed from the words")
    s.add_argument("--voices", help=f"with --lang: one free voice for the whole cast ({', '.join(FREE_PROVIDERS)}), as "
                                    "`film --voices`")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("motion", help="a silent clay preview of one scene or shot, to check the direction")
    s.add_argument("project")
    s.add_argument("--scene", required=True)
    s.add_argument("--shot", type=int, help="film only this shot (numbers as in `sastudio direct`)")
    s.add_argument("--preset", choices=["draft", "preview", "final"], help="960x540 (default), 1280x720 or 1920x1080")
    s.add_argument("--out", help="an .mp4 file, or a folder to put the clip in (default: build/motion/ in the project)")
    s.set_defaults(fn=cmd_motion)

    s = sub.add_parser("script", help="print the resolved script (what is shown and what is spoken)")
    s.add_argument("project")
    s.add_argument("--lang")
    s.add_argument("--scenes")
    s.set_defaults(fn=cmd_script)

    s = sub.add_parser("sounds", help="the sounds the engine makes: list them, hear one, or install a pack of recordings")
    s.add_argument("action", choices=["list", "preview", "install"])
    s.add_argument("name", nargs="?", help="preview: the kind of sound (footstep, sit, door_close...); install: the pack")
    s.add_argument("--surface", help="preview: what it happens on (wood, tile, carpet, rug, stone, pavement)")
    s.add_argument("--seconds", type=float, default=2.0, help="preview: how long, for sounds that last")
    s.add_argument("--count", type=int, default=1, help="preview: how many, 0.6 s apart (a few footsteps)")
    s.add_argument("--pack", help="preview: take the recording from an installed pack")
    s.add_argument("-o", "--out", help="preview: the WAV file to write")
    s.set_defaults(fn=cmd_sounds)

    s = sub.add_parser("voices", help="plan or generate dialogue audio")
    s.add_argument("action", choices=["plan", "generate", "lexicon", "install"])
    s.add_argument("project")
    s.add_argument("--voices", choices=FREE_PROVIDERS,
                   help="plan or generate with one free provider for the whole cast, as in render --voices")
    s.add_argument("--lang")
    s.add_argument("--scenes")
    s.add_argument("--live", action="store_true", help="allow paid API requests (needs a budget)")
    s.add_argument("--max-characters", type=int, help="billable character budget for this run")
    s.add_argument("--max-requests", type=int)
    s.add_argument("--format", choices=["elevenlabs-rules", "elevenlabs-pls", "sarvam-dict"], default="elevenlabs-rules")
    s.add_argument("--out", default="pronunciations.json")
    s.set_defaults(fn=cmd_voices)

    s = sub.add_parser("credentials", help="show which API keys are set (never their values)")
    s.add_argument("project", nargs="?")
    s.set_defaults(fn=cmd_credentials)

    s = sub.add_parser("render", help="render the film or some scenes")
    s.add_argument("project")
    s.add_argument("--scenes", help="comma-separated scene ids")
    s.add_argument("--lang")
    s.add_argument("--preset", choices=["draft", "preview", "final"])
    s.add_argument("--voice-fallback", choices=["offline", "kokoro"],
                   help="for lines with no generated audio yet: kokoro (free neural voice) or offline (placeholder)")
    s.add_argument("--voices", choices=FREE_PROVIDERS,
                   help="one free voice provider for the whole cast in this render, whatever the project says")
    s.add_argument("--burn-subtitles", action="store_true")
    s.add_argument("--allow-placeholder-contacts", action="store_true",
                   help="allow a final film whose reporting address is an example placeholder (demos only)")
    s.add_argument("--jobs", type=int)
    from .render.clay import engine_included

    clay_in = engine_included()
    s.add_argument("--renderer", choices=["cards", "clay"],
                   help="cards (any computer) or clay (Blender, GPU recommended)" if clay_in
                   else "cards (the default). The clay engine files are missing from this installation")
    s.set_defaults(fn=cmd_render)

    s = sub.add_parser("clay", help="build clay characters or render their portraits (needs Blender)" if clay_in
                       else "clay tools (the engine files are missing from this installation)")
    s.add_argument("action", choices=["build", "portraits"])
    s.add_argument("project")
    s.add_argument("--force", action="store_true", help="replace existing portraits")
    s.add_argument("--jobs", type=int, default=2)
    s.set_defaults(fn=cmd_clay)

    s = sub.add_parser("clean", help="delete scene videos and work files (keeps finished films and the voice cache)")
    s.add_argument("project")
    s.add_argument("--shots", action="store_true",
                   help="instead: list filmed clay shots that a newer filming replaced (a dry run unless --yes)")
    s.add_argument("--all", action="store_true", help="with --shots: every filmed clay shot")
    s.add_argument("--yes", action="store_true", help="with --shots: really delete them")
    s.set_defaults(fn=cmd_clean)
    return ap


def _utf8_output() -> None:
    """Dialogue may be Hindi or any script. On Windows, piped or redirected output defaults to a
    legacy code page that cannot encode it, so switch such streams to UTF-8 instead of crashing."""
    for stream in (sys.stdout, sys.stderr):
        enc = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if enc != "utf8" and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):  # pragma: no cover - stream already written to in an odd state
                pass
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(line_buffering=True)  # progress of a long render shows up in a log as it happens
            except (ValueError, OSError):  # pragma: no cover
                pass


def _terminated(signum, frame):
    raise KeyboardInterrupt  # a polite stop (kill, a service manager) cleans up like Ctrl+C: no Blender is left behind


def main(argv: list[str] | None = None) -> int:
    _utf8_output()
    a = parser().parse_args(argv)
    import signal
    import threading

    previous = signal.getsignal(signal.SIGTERM) if threading.current_thread() is threading.main_thread() else None
    if previous is not None:
        signal.signal(signal.SIGTERM, _terminated)
    try:
        return a.fn(a)
    except StudioError as e:
        print(f"error: {e.message}", file=sys.stderr)
        if e.hint:
            print(f"  fix: {e.hint}", file=sys.stderr)
        return e.exit_code
    except KeyboardInterrupt:
        print("Interrupted. Finished voices and scenes are kept; run the same command again to continue.", file=sys.stderr)
        return 130
    except OSError as e:  # the computer, not the project: permissions, a full disk, a missing drive
        where = f": {e.filename}" if getattr(e, "filename", None) else ""
        print(f"error: {e.strerror or e}{where}", file=sys.stderr)
        if e.errno == errno.ENOSPC:
            print("  fix: free some disk space and run the same command again; finished work is kept.", file=sys.stderr)
        else:
            print("  fix: check that the folder exists and that you are allowed to write to it.", file=sys.stderr)
        return 1
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
