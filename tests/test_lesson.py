"""The lesson page (sastudio lesson, #25): the same script as a film, as an accessible web page.

The first tests read the HTML; the last ones (marked a11y) open it in Chromium and run axe on it, try it with the
keyboard and at 320 CSS pixels wide (200% zoom on a 640-pixel window). They need the a11y group:
uv sync --group a11y && uv run playwright install chromium."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from sastudio.cli import main
from sastudio.project import load_project

DEVANAGARI = re.compile(r"[ऀ-ॿ]")


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    """The starter and india templates as new projects, and their lesson pages in every language."""
    root = tmp_path_factory.mktemp("lesson")
    out = {}
    for tpl in ("starter", "india"):
        assert main(["init", str(root / tpl), "--template", tpl]) == 0
        from sastudio.lesson import make

        for p in make(load_project(root / tpl), out=root / f"{tpl}_pages"):
            out[(tpl, p.name.split(".")[-3])] = p
    return out


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.attrs, self.text = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


def _read(path: Path) -> Tags:
    t = Tags()
    t.feed(path.read_text("utf-8"))
    return t


def test_every_line_its_speaker_each_key_point_and_where_to_report_are_on_the_page(pages):
    p = load_project(pages[("starter", "en-IN")].parent.parent / "starter")
    html = pages[("starter", "en-IN")].read_text("utf-8")
    import html as H

    text = H.unescape(html)
    for sc in (s for s in p.scenes if s.enabled):
        for ln in sc.lines:
            line = p.display(ln.template_for("en-IN", p.language, p.fallback), "en-IN")
            assert line in text, (sc.id, ln.id)
            if ln.who:
                assert f"{p.characters[ln.who].name}:" in text
        key = p.display(sc.field_for("takeaway", "en-IN", p.language), "en-IN")
        assert not key or key in text
    assert p.org["security_email"] in text and f'href="mailto:{p.org["security_email"]}"' in html


@pytest.mark.parametrize(("tpl", "lang"), [("starter", "en-IN"), ("india", "en-IN"), ("india", "hi-IN"), ("india", "hi-Latn")])
def test_the_page_is_built_for_reading_by_anyone(pages, tpl, lang):
    path = pages[(tpl, lang)]
    html = path.read_text("utf-8")
    t = _read(path)
    assert re.search(rf'<html lang="{lang}"', html)
    assert t.tags.count("h1") == 1 and {"header", "nav", "main", "footer"} <= set(t.tags)
    assert t.attrs[t.tags.index("a")][1].get("href") == "#main"          # the first thing a keyboard reaches: skip
    assert "<script" not in html.lower() and "@import" not in html
    assert all(a.get("src", "").startswith("data:image/webp;base64,") for tag, a in t.attrs if tag == "img")
    assert all(a.get("alt") for tag, a in t.attrs if tag == "img")
    assert "default-src 'none'" in html                   # nothing from anywhere else, no tracking
    assert path.stat().st_size < 150_000                  # small enough to send on a messaging app
    if lang == "hi-Latn":
        assert not DEVANAGARI.search("".join(t.text)), "hi-Latn is Hindi in Roman letters, labels included"
    if lang == "hi-IN":
        assert DEVANAGARI.search("".join(t.text))


def test_a_project_s_words_never_become_markup_or_a_script_link(tmp_path):
    from sastudio.lesson import make

    assert main(["init", str(tmp_path / "p")]) == 0
    f = tmp_path / "p" / "studio.yaml"
    yml = f.read_text("utf-8")
    f.write_text(re.sub(r'reporting_url: "[^"]*"', 'reporting_url: "javascript:alert(1)"', yml, count=1), "utf-8")
    from sastudio.errors import ConfigError

    with pytest.raises(ConfigError, match="reporting_url"):        # only https:// ever reaches a link
        load_project(tmp_path / "p")
    f.write_text(yml, "utf-8")
    scene = sorted((tmp_path / "p" / "scenes").glob("*.yaml"))[0]
    s = scene.read_text("utf-8")
    s = re.sub(r'(say: ")', r'\1<script>alert(2)</script> <img src=x onerror=alert(3)> ', s, count=1)
    scene.write_text(s, "utf-8")
    html = make(load_project(tmp_path / "p"), "en-IN", tmp_path / "out")[0].read_text("utf-8")
    assert "<script" not in html and "<img src=x" not in html and "&lt;script&gt;" in html
    assert 'href="javascript:' not in html


def test_the_colours_keep_4_5_to_1_whatever_the_palette():
    from sastudio.lesson import colours
    from sastudio.render.style import contrast

    class P:
        def __init__(self, palette):
            self.org = {"palette": palette}

    for pal in ({}, {"background": "#777777", "text": "#888888", "primary": "#7a7a7a"},
                {"background": "#101010", "text": "#202020", "primary": "#ffcc00"}, {"background": "not a colour"}):
        c = colours(P(pal))
        assert contrast(c["bg"], c["text"]) >= 4.5 and contrast(c["bg"], c["lead"]) >= 4.5, pal
        assert contrast(c["tint"], c["text"]) >= 4.5 and contrast(c["tint"], c["lead"]) >= 4.5, pal


def test_lesson_writes_beside_the_film_by_default_and_says_how_big_it_is(tmp_path, capsys):
    assert main(["init", str(tmp_path / "p")]) == 0
    assert main(["lesson", str(tmp_path / "p")]) == 0
    out = capsys.readouterr().out
    page = next((tmp_path / "p" / "build" / "en-IN").glob("*.en-IN.lesson.html"))
    assert str(page) in out and " KB" in out


# ------------------------------------------------------------------ in a browser
@pytest.fixture(scope="module")
def browser():
    import os

    if os.environ.get("SASTUDIO_REQUIRE_A11Y") == "1":       # the Accessibility workflow: missing is a failure
        import axe_playwright_python  # noqa: F401
        import playwright.sync_api as pw
    else:
        pw = pytest.importorskip("playwright.sync_api", reason="needs the a11y group: uv sync --group a11y")
        pytest.importorskip("axe_playwright_python", reason="needs the a11y group: uv sync --group a11y")
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:      # the browser itself is installed separately
            if os.environ.get("SASTUDIO_REQUIRE_A11Y") == "1":
                raise
            pytest.skip(f"Chromium is not installed for Playwright: {e}".splitlines()[0])
        yield b
        b.close()


@pytest.mark.a11y
@pytest.mark.parametrize(("tpl", "lang"), [("starter", "en-IN"), ("india", "hi-IN"), ("india", "hi-Latn")])
def test_axe_finds_nothing_on_the_page(pages, browser, tpl, lang):
    from axe_playwright_python.sync_playwright import Axe

    page = browser.new_page()
    page.goto(pages[(tpl, lang)].as_uri())
    res = Axe().run(page, options={"runOnly": {"type": "tag", "values": [
        "wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]}})
    found = [(v["id"], v["help"], len(v["nodes"])) for v in res.response["violations"]]
    assert found == [], found
    assert res.response["passes"]      # it ran
    page.close()


@pytest.mark.a11y
def test_the_page_works_with_the_keyboard_and_reflows_at_320_pixels(pages, browser):
    page = browser.new_page(viewport={"width": 320, "height": 640})
    page.goto(pages[("starter", "en-IN")].as_uri())
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.getAttribute('href')") == "#main"
    assert page.evaluate("getComputedStyle(document.activeElement).position") == "static"   # seen when focused
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "main"
    page.keyboard.press("Shift+Tab")
    hrefs = []
    page.goto(pages[("starter", "en-IN")].as_uri())
    for _ in range(4):
        page.keyboard.press("Tab")
        hrefs.append(page.evaluate("document.activeElement.getAttribute('href')"))
    assert hrefs[0] == "#main" and hrefs[1:] == ["#scene-1", "#scene-2", "#scene-3"]
    page.emulate_media(media="print")
    assert page.evaluate("getComputedStyle(document.querySelector('nav')).display") == "none"
    page.close()

