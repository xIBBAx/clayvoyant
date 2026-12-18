import json
import os

import pytest

from sastudio.cli import main
from sastudio.project import load_project
from sastudio.subtitles import Cue, check, chunk, cues_for_line, to_srt, to_vtt, wrap

from .conftest import HAS_FFMPEG, write_project


# ------------------------------------------------------------------ subtitles
def test_wrap_and_chunk_limits():
    text = "If something feels off, stop and check, then tell the security team at security at example dot com right away."
    for c in chunk(text):
        lines = wrap(c)
        assert len(lines) <= 2 and all(len(x) <= 42 for x in lines)
    assert wrap("short") == ["short"]


def test_cues_cover_the_line():
    cues = cues_for_line("One sentence here. Another sentence follows it closely and is long enough to split.", 1.0, 6.0,
                         speaker="Ana", line_id="l1")
    assert cues[0].start == 1.0 and abs(cues[-1].end - 6.0) < 1e-6
    assert all(a.end <= b.start + 1e-6 for a, b in zip(cues, cues[1:]))


def test_srt_vtt_format_and_markup_escape():
    cues = [Cue(0.0, 1.5, "Hello <b>world</b>", "Ana", "l1"), Cue(3661.25, 3662.0, "Second", "Dev", "l2")]
    srt = to_srt(cues)
    assert "1\n00:00:00,000 --> 00:00:01,500\nHello ‹b›world‹/b›" in srt
    assert "01:01:01,250 --> 01:01:02,000" in srt
    vtt = to_vtt(cues, language="en-IN")
    assert vtt.startswith("WEBVTT") and "<v Ana>Hello" in vtt and "00:00:00.000 --> 00:00:01.500" in vtt


def test_subtitle_checks_flag_overlap_and_speed():
    warns = check([Cue(0, 1, "x" * 40, "A", "a"), Cue(0.5, 2, "ok", "B", "b")])
    assert any("overlap" in w for w in warns) and any("per second" in w for w in warns)


# ------------------------------------------------------------------ CLI
def test_cli_validate_exit_codes(project_dir, capsys):
    assert main(["validate", str(project_dir)]) == 0
    t = (project_dir / "studio.yaml").read_text(encoding="utf-8").replace("who: dev, say", "who: zed, say")
    (project_dir / "studio.yaml").write_text(t, encoding="utf-8")
    assert main(["validate", str(project_dir)]) == 2


def test_cli_credentials_never_prints_values(project_dir, capsys, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk-very-secret-value")
    assert main(["credentials", str(project_dir)]) == 0
    out = capsys.readouterr().out
    assert "sk-very-secret-value" not in out and "set (20 characters)" in out


def test_cli_init_refuses_non_empty(tmp_path, capsys):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "file").write_text("keep", encoding="utf-8")
    assert main(["init", str(tmp_path / "x")]) != 0
    assert (tmp_path / "x" / "file").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("template", ["starter", "short", "education"])
def test_templates_validate_cleanly(tmp_path, template, capsys):
    dest = tmp_path / template
    assert main(["init", str(dest), "--template", template]) == 0
    assert main(["validate", str(dest), "--strict"]) == 0


def test_lexicon_export(tmp_path):
    dest = tmp_path / "s"
    main(["init", str(dest), "--template", "short"])
    for fmt in ("elevenlabs-rules", "elevenlabs-pls", "sarvam-dict"):
        out = tmp_path / f"lex.{fmt}"
        assert main(["voices", "lexicon", str(dest), "--format", fmt, "--out", str(out)]) == 0
        assert out.stat().st_size > 20
    d = json.loads((tmp_path / "lex.sarvam-dict").read_text(encoding="utf-8"))
    assert d["pronunciations"]["hi-IN"]["Aarav"] == "आरव"


# ------------------------------------------------------------------ end-to-end build
@pytest.mark.skipif(not HAS_FFMPEG, reason="needs FFmpeg")
def test_build_end_to_end(project_dir):
    from sastudio.build import build, probe_summary

    p = load_project(project_dir)
    res = build(p, preset="draft", jobs=2, log=lambda m: None)
    probe = probe_summary(res.video)
    man = json.loads(res.manifest.read_text(encoding="utf-8"))
    total = sum(s["frames"] for s in man["scenes"])
    assert probe["video_frames"] == total and probe["fps"] == "24/1"
    assert abs(probe["audio_seconds"] - total / 24) < 0.1
    assert probe["audio_rate"] == 48000 and probe["color"][0] == "bt709"
    # the fixture uses example.com: a draft is allowed, but the manifest records it
    assert any(w.startswith("Placeholder reporting contacts") for w in man["warnings"])
    assert res.srt.read_text(encoding="utf-8").count("-->") >= 3 and res.vtt.read_text(encoding="utf-8").startswith("WEBVTT")
    assert str(project_dir) not in res.manifest.read_text(encoding="utf-8")  # no local paths leak into the manifest
    # second build: nothing re-rendered
    res2 = build(load_project(project_dir), preset="draft", jobs=2, log=lambda m: None)
    assert res2.rendered == [] and len(res2.reused) == len(man["scenes"])
    # rename a character: only scenes that show the name re-render
    t = (project_dir / "studio.yaml").read_text(encoding="utf-8").replace("    name: Dev\n", "    name: Aarav\n")
    (project_dir / "studio.yaml").write_text(t, encoding="utf-8")
    res3 = build(load_project(project_dir), preset="draft", jobs=2, log=lambda m: None)
    assert "one" in res3.rendered and "Aarav" in res3.srt.read_text(encoding="utf-8")


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs FFmpeg")
def test_build_single_scene_and_dependency_guard(project_dir):
    from sastudio.build import build
    from sastudio.errors import ConfigError

    p = load_project(project_dir)
    res = build(p, scene_ids=["one"], preset="draft", log=lambda m: None)
    assert res.video.exists()
    with pytest.raises(ConfigError):
        build(load_project(project_dir), scene_ids=["two"], preset="draft", log=lambda m: None)


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs FFmpeg")
def test_paid_lines_without_audio_need_explicit_fallback(tmp_path):
    from sastudio.build import build
    from sastudio.errors import RenderError

    root = write_project(tmp_path / "p", dev_provider="sarvam", dev_extra=', model: "bulbul:v3", speaker: shubh')
    with pytest.raises(RenderError):
        build(load_project(root), preset="draft", log=lambda m: None)
    res = build(load_project(root), preset="draft", fallback="offline", log=lambda m: None)
    man = json.loads(res.manifest.read_text(encoding="utf-8"))
    assert man["voices"]["placeholder_lines"] == ["l2"]


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs FFmpeg")
def test_output_outside_project_refused(tmp_path):
    from sastudio.build import build
    from sastudio.errors import ConfigError

    root = write_project(tmp_path / "p")
    t = (root / "studio.yaml").read_text(encoding="utf-8").replace("  output: build", "  output: ../outside")
    (root / "studio.yaml").write_text(t, encoding="utf-8")
    with pytest.raises(ConfigError):
        build(load_project(root), preset="draft", log=lambda m: None)
    assert not (tmp_path / "outside").exists()


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("SASTUDIO_LIVE_TESTS") != "1", reason="paid API tests are opt-in")
def test_live_placeholder():
    """Opt-in hook for real-provider tests (SASTUDIO_LIVE_TESTS=1). No live test is implemented yet."""


def test_a_quote_in_a_concat_list_is_escaped_and_a_line_break_refused():
    from pathlib import Path

    from sastudio.audio import ffmpeg as ff
    from sastudio.errors import RenderError

    assert ff.concat_entry(Path("/home/d'souza/a.mp4")) == "file '/home/d'\\''souza/a.mp4'"
    with pytest.raises(RenderError, match="line break"):
        ff.concat_entry(Path("/tmp/two\nlines/a.mp4"))


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs FFmpeg")
def test_a_project_in_a_folder_with_an_apostrophe_builds_and_shares(project_dir, tmp_path, monkeypatch):
    """The scenes were joined, and the phone film laid out, through an FFmpeg list that wrote every path between
    single quotes without escaping a quote inside it: a project under C:\\Users\\D'Souza, or any folder named with an
    apostrophe, rendered every scene and then failed with `Impossible to open '.../DSouza'`."""
    import shutil
    import tempfile
    from pathlib import Path

    from sastudio.build import build, probe_summary
    from sastudio.share import share

    temp = tmp_path / "D'Souza Temp"         # Windows keeps %TEMP% inside the user's own folder
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    root = tmp_path / "D'Souza's films" / "p"
    shutil.copytree(project_dir, root)
    res = build(load_project(root), preset="draft", jobs=2, log=lambda m: None)
    assert probe_summary(res.video)["video_frames"] > 0
    out = share(load_project(root), log=lambda m: None)
    assert out and all(Path(o).stat().st_size > 0 for o in (out if isinstance(out, list) else [out]))


def test_a_misspelt_scene_id_is_refused_before_any_work(project_dir, capsys):
    """`--scenes nosuch` used to render nothing and end in `Joining scenes failed: [concat] No files to concat` (#66)."""
    from sastudio.cli import main
    from sastudio.errors import ConfigError

    p = load_project(project_dir)
    with pytest.raises(ConfigError, match="No scene with id 'nosuch'") as e:
        p.enabled_scenes(["one", "nosuch"])
    assert "one" in e.value.hint and "two" in e.value.hint
    assert [s.id for s in p.enabled_scenes(["two"])] == ["two"]
    for cmd in ("render", "validate", "check", "direct", "share"):
        assert main([cmd, str(project_dir), "--scenes", "nosuch"]) == ConfigError.exit_code, cmd
        assert "No scene with id 'nosuch'" in capsys.readouterr().err, cmd
    assert not (project_dir / "build").exists() and not (project_dir / ".studio" / "work").exists()
@pytest.mark.skipif(not HAS_FFMPEG, reason="needs FFmpeg")
def test_a_failed_scene_keeps_the_scenes_that_finished(project_dir, monkeypatch):
    """The first scene that failed raised before the others' stamps were written, so a scene rendered in the same
    run was rendered again next time, though its video was there (#65)."""
    from concurrent.futures import ThreadPoolExecutor

    from sastudio import build as B
    from sastudio.errors import RenderError

    real = B._render_one
    finished = []

    def one_fails(tl, *a, **k):
        if tl.id == "one":
            raise RenderError("the scene could not be drawn")
        out = real(tl, *a, **k)
        finished.append(tl.id)
        return out

    monkeypatch.setattr(B, "ProcessPoolExecutor", ThreadPoolExecutor)     # the same pool, in threads that see the patch
    monkeypatch.setattr(B, "_render_one", one_fails)
    with pytest.raises(RenderError, match="could not be drawn"):
        B.build(load_project(project_dir), preset="draft", jobs=2, log=lambda m: None)
    monkeypatch.setattr(B, "_render_one", real)
    res = B.build(load_project(project_dir), preset="draft", jobs=2, log=lambda m: None)
    assert finished and set(finished) <= set(res.reused), (finished, res.reused)    # nothing finished is drawn again
    assert "one" in res.rendered


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs FFmpeg")
def test_a_project_moved_elsewhere_reuses_its_scenes(project_dir, tmp_path):
    """A scene's key held each take's full path, so a project copied or moved to another folder rendered every scene
    again although nothing in it had changed (#67)."""
    import shutil

    from sastudio.build import build

    first = build(load_project(project_dir), preset="draft", jobs=2, log=lambda m: None)
    assert first.rendered
    moved = tmp_path / "elsewhere" / "proj"
    shutil.copytree(project_dir, moved)
    again = build(load_project(moved), preset="draft", jobs=2, log=lambda m: None)
    assert again.rendered == [] and sorted(again.reused) == sorted(first.rendered)


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs FFmpeg")
def test_how_text_is_shaped_is_part_of_a_scene_s_key(project_dir, monkeypatch):
    """Whether Pillow shapes text with Raqm changes how Hindi and the other Indian scripts are drawn, but scenes drawn
    without it were reused after it was installed (#67)."""
    from sastudio.build import build
    from sastudio.render import style

    first = build(load_project(project_dir), preset="draft", jobs=2, log=lambda m: None)
    monkeypatch.setattr(style, "HAS_RAQM", not style.HAS_RAQM)
    again = build(load_project(project_dir), preset="draft", jobs=2, log=lambda m: None)
    assert again.reused == [] and sorted(again.rendered) == sorted(first.rendered)
