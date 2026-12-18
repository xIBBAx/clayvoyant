"""Lessons: the film's script as one accessible web page per language, for everyone a film does not suit.

A person using a screen reader, a person who needs text at twice the size, a person on a slow connection and a person
who wants a printed handout are all better served by real text made from the same script. Each page holds every scene:
its people (portraits with alt text), every line with its speaker, every card, the key point, and where to report.

The page stands alone and stays small enough to send on a messaging app: no scripts, no fonts or pictures from
anywhere else (its Content-Security-Policy refuses them), no tracking. It is set in relative units so it reflows at
200% zoom, colours keep 4.5:1 contrast, landmarks and headings let a keyboard or a screen reader move scene by scene,
and it prints as a handout. Every word comes from the project and is escaped: a project's text never becomes markup.
"""

from __future__ import annotations

import base64
import io
import re
from html import escape
from pathlib import Path

from .build import UI_LABELS, _by_lang, ui_label, visuals
from .render import style as S
from .safepath import ensure_output_dir, safe_name

PORTRAIT_H = 160          # pixels: enough for a face, a few kilobytes each
_EMAIL = re.compile(r"[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+")


def _label(project, key: str, lang: str, who: str | None = None) -> str:
    """An on-page label in `lang` (build.UI_LABELS, or the project's own). In "Portrait of {name}" the name is the
    character's own token, so the project writes it the way it writes them everywhere (Roman letters in hi-Latn)."""
    if who is None:
        return ui_label(project, key, lang)
    own = (project.data["project"].get("labels") or {}).get(key)
    raw = _by_lang(own, lang) or _by_lang(UI_LABELS[key], lang)
    return project.display(raw.replace("{name}", "{" + who + "}"), lang)


def _html_lang(lang: str) -> str:
    """The page's language as browsers and screen readers read it: hi-IN -> hi-IN, hi-Latn -> hi-Latn."""
    return lang if re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", lang) else "en"


def _mix(a: str, b: str, t: float) -> str:
    ra, rb = S.rgb(a), S.rgb(b)
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ra, rb, strict=True))


def colours(project) -> dict:
    """The page's two colours and their shades, each kept at 4.5:1 with what it is read against (WCAG 2.2 AA)."""
    pal = S.Palette.from_config(project.org.get("palette"))
    bg = pal.background if re.fullmatch(r"#[0-9A-Fa-f]{6}", pal.background or "") else "#FFFFFF"
    if max(S.contrast(bg, "#FFFFFF"), S.contrast(bg, "#111111")) < 4.5:
        bg = "#FFFFFF"          # a mid grey has no text colour readable on it: the page is white instead
    text = S.readable_on(bg, pal.text if re.fullmatch(r"#[0-9A-Fa-f]{6}", pal.text or "") else "#1C1C1E")
    lead = pal.primary if re.fullmatch(r"#[0-9A-Fa-f]{6}", pal.primary or "") and S.contrast(bg, pal.primary) >= 4.5 else text
    tint = _mix(bg, lead, .08)
    if S.contrast(tint, text) < 4.5 or S.contrast(tint, lead) < 4.5:
        tint = bg
    return {"bg": bg, "text": text, "lead": lead, "tint": tint}


def _portrait(im) -> str:
    """A small WebP of a portrait, as a data URI."""
    im = im.convert("RGBA")
    w = max(1, round(im.width * PORTRAIT_H / max(1, im.height)))
    im = im.resize((w, PORTRAIT_H))
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=80, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _report(project, lang: str) -> str:
    """Where to report, as links that can only be an email address or a web address."""
    org = project.org
    parts = []
    mail = str(org.get("security_email") or "").strip()
    if _EMAIL.fullmatch(mail):
        parts.append(f'<a href="mailto:{escape(mail, quote=True)}">{escape(mail)}</a>')
    url = str(org.get("reporting_url") or "").strip()
    if url:
        safe = url.lower().startswith(("https://", "http://"))
        parts.append(f'<a href="{escape(url, quote=True)}">{escape(url)}</a>' if safe else escape(url))
    if not parts:
        return ""
    return (f'<footer id="report"><h2>{escape(_label(project, "report_heading", lang))}</h2>'
            f'<p>{escape(_label(project, "report_prompt", lang))} {" · ".join(parts)}</p></footer>')


CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
html { font-size: 112.5%%; }
@media (prefers-reduced-motion: no-preference) { html { scroll-behavior: smooth; } }
body { margin: 0 auto; max-width: 42rem; padding: 1.5rem 1.25rem 3rem; background: %(bg)s; color: %(text)s;
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", "Noto Sans Devanagari", "Nirmala UI",
  sans-serif; font-weight: 400; line-height: 1.6; overflow-wrap: break-word; }
h1, h2, h3 { color: %(lead)s; font-weight: 700; line-height: 1.25; }
h1 { font-size: 2rem; margin: .25rem 0 1rem; }
h2 { font-size: 1.4rem; margin: 2.5rem 0 .75rem; }
h3 { font-size: 1rem; margin: 1.25rem 0 .25rem; }
p, li { font-size: 1rem; }
a { color: %(lead)s; text-decoration: underline; text-underline-offset: .15em; }
a:focus-visible, main:focus-visible, section:focus-visible { outline: .2rem solid %(text)s; outline-offset: .2rem; }
.skip { position: absolute; left: -999rem; }
.skip:focus { position: static; display: inline-block; margin-bottom: 1rem; }
.org { margin: 0; font-weight: 700; }
nav ol, .script { padding-left: 1.5rem; }
.people { display: flex; flex-wrap: wrap; gap: 1rem; list-style: none; padding: 0; margin: .5rem 0 1rem; }
.people figure { margin: 0; }
.people img { display: block; height: 8rem; width: auto; max-width: 100%%; }
.script li { margin: .5rem 0; }
.card { font-weight: 700; }
.key { background: %(tint)s; padding: .75rem 1rem; margin: 1rem 0; }
.key h3 { margin-top: 0; }
@media print {
  .skip, nav, .back { display: none; }
  body { max-width: none; padding: 0; background: #fff; color: #000; }
  section { break-before: page; }
  a[href^="http"]::after { content: " (" attr(href) ")"; }
}
"""


def page(project, lang: str) -> str:
    """The lesson in `lang` as one HTML document."""
    project_lang = project.language
    names = {cid: (c.text_view().form("name", lang) or c.name) for cid, c in project.characters.items()}
    vis = visuals(project, False, set())[0]
    pics: dict[str, str] = {}

    def portrait(cid: str) -> str | None:
        if cid not in pics:
            clay = project.path(f"assets/characters/{cid}_clay.png", f"characters.{cid} clay portrait", must_exist=False)
            im = S.load_image(clay) if clay.is_file() else vis.portraits.get(cid)
            pics[cid] = _portrait(im) if im is not None else ""
        return pics[cid] or None

    title = project.display(project.title_for(lang), lang)
    org = escape(str(project.org.get("name") or ""))
    scenes = [s for s in project.scenes if s.enabled]
    out = [f'<a class="skip" href="#main">{escape(_label(project, "skip", lang))}</a>',
           f'<header>{f"<p class=org>{org}</p>" if org else ""}<h1>{escape(title)}</h1></header>',
           f'<nav aria-labelledby="contents"><h2 id="contents">{escape(_label(project, "scenes", lang))}</h2><ol>']
    for i, sc in enumerate(scenes, 1):
        out.append(f'<li><a href="#scene-{i}">{escape(project.display(sc.field_for("title", lang, project_lang), lang))}</a></li>')
    out.append('</ol></nav><main id="main" tabindex="-1">')
    cast = []
    for sc in scenes:
        for ln in sc.lines:
            if ln.who and ln.who not in cast:
                cast.append(ln.who)
    figs = []
    for cid in cast:
        src = portrait(cid)
        if src:
            alt = _label(project, "portrait_of", lang, who=cid)
            figs.append(f'<li><figure><img src="{src}" alt="{escape(alt, quote=True)}"><figcaption>'
                        f"{escape(names[cid])}</figcaption></figure></li>")
    if figs:       # each portrait once: the page stays small enough to send
        out.append(f'<section aria-labelledby="people"><h2 id="people">{escape(_label(project, "people", lang))}</h2>'
                   f'<ul class="people">{"".join(figs)}</ul></section>')
    for i, sc in enumerate(scenes, 1):
        stitle = project.display(sc.field_for("title", lang, project_lang), lang)
        out.append(f'<section id="scene-{i}" aria-labelledby="scene-{i}-title"><h2 id="scene-{i}-title">{escape(stitle)}</h2>')
        headline = project.display(sc.field_for("headline", lang, project_lang), lang)
        if headline:
            out.append(f"<p><strong>{escape(headline)}</strong></p>")
        who = []
        for ln in sc.lines:
            if ln.who and ln.who not in who:
                who.append(ln.who)
        if who:
            out.append(f"<p>{escape(_label(project, 'in_scene', lang))}: {escape(', '.join(names[c] for c in who))}</p>")
        out.append('<ol class="script">')
        for ln in sc.lines:
            text = project.display(ln.template_for(lang, project_lang, project.fallback), lang)
            if ln.is_card:
                out.append(f'<li class="card">{escape(_label(project, "on_screen", lang))}: {escape(text)}</li>')
            else:
                out.append(f"<li><strong>{escape(names[ln.who])}:</strong> {escape(text)}</li>")
        out.append("</ol>")
        takeaway = project.display(sc.field_for("takeaway", lang, project_lang), lang)
        if takeaway:
            out.append(f'<div class="key"><h3>{escape(_label(project, "key_point", lang))}</h3><p>{escape(takeaway)}</p></div>')
        out.append(f'<p class="back"><a href="#contents">{escape(_label(project, "back", lang))}</a></p></section>')
    out.append("</main>")
    out.append(_report(project, lang))
    css = CSS % colours(project)
    return ("<!DOCTYPE html>\n"
            f'<html lang="{_html_lang(lang)}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">"
            '<meta name="referrer" content="no-referrer">'
            f"<title>{escape(title)}</title><style>{css}</style></head><body>" + "".join(out) + "</body></html>\n")


def make(project, lang: str | None = None, out: Path | None = None) -> list[Path]:
    """Write the lesson page of each language (or one): next to the film in build/<lang>/, or every language into one
    folder named on the command line. -> the pages written."""
    from .errors import ConfigError

    langs = [lang] if lang else list(project.languages)
    for la in langs:
        if la not in project.languages:
            raise ConfigError(f"This project has no {la} text.", f"Languages: {', '.join(project.languages)}.")
    written = []
    base = safe_name(project.title or "lesson")
    for la in langs:
        if out is not None:
            folder = Path(out)
            folder.mkdir(parents=True, exist_ok=True)
        else:
            folder = ensure_output_dir(project.root, f"{project.render_cfg.get('output') or 'build'}/{la}")
        path = folder / f"{base}.{la}.lesson.html"
        path.write_text(page(project, la), "utf-8")
        written.append(path)
    return written
