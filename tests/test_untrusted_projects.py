"""What a project from someone else could still reach before #68, each closed: files linked out of the folders that are
scanned, a model folder it names, the jobs it ships, a library entry written with backslashes, its .env, and files too
deep or too big to read."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from sastudio.errors import ConfigError, ProviderError, UnsafePathError
from sastudio.project import load_project

from .conftest import write_project


def _link(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let a test make symbolic links")


def test_a_recording_linked_from_outside_the_project_is_refused(tmp_path):
    from sastudio.voices.registry import get_provider

    root = write_project(tmp_path / "p")
    private = tmp_path / "private.wav"
    private.write_bytes(b"RIFF....WAVE")
    _link(root / "recordings" / "en-IN" / "l1.wav", private)
    rec = get_provider("recorded", {"_project_root": str(root)})
    with pytest.raises(UnsafePathError, match="leads outside the project"):
        rec._file("l1", "en-IN")


def test_a_sound_linked_from_outside_the_library_is_not_used(tmp_path):
    from sastudio.sound.kit import Kit

    lib = tmp_path / "p" / "sounds"
    (lib / "door_close").mkdir(parents=True)
    (lib / "door_close" / "own.wav").write_bytes(b"RIFF")
    private = tmp_path / "private.wav"
    private.write_bytes(b"RIFF")
    _link(lib / "door_close" / "a_private.wav", private)
    assert [p.name for p in Kit([lib]).files("door_close", None)] == ["own.wav"]


def test_a_clay_portrait_linked_from_outside_is_not_put_on_a_poster(tmp_path):
    from sastudio import posters

    root = write_project(tmp_path / "p")
    f = root / "studio.yaml"            # a scene with a lesson gets a poster
    f.write_text(f.read_text("utf-8").replace("    lines:\n", "    takeaway: \"Lock your screen.\"\n    lines:\n", 1), "utf-8")
    outside = tmp_path / "photo.png"
    from PIL import Image

    Image.new("RGB", (8, 8)).save(outside)
    _link(root / "assets" / "characters" / "ana_clay.png", outside)
    with pytest.raises(UnsafePathError):
        posters.make(load_project(root))


def test_a_kokoro_model_folder_is_checked_by_its_checksum_not_its_size(tmp_path):
    from sastudio.voices import kokoro

    d = tmp_path / "models"
    d.mkdir()
    for name, (_url, _sha, size) in kokoro.FILES.items():
        with open(d / name, "wb") as fh:
            fh.truncate(size)               # the right size, nothing in it
    assert kokoro.installed({"model_dir": str(d)})
    with pytest.raises(ProviderError, match="SHA-256 differs"):
        kokoro.verify_model({"model_dir": str(d)})


def test_a_filmed_job_in_a_project_uses_the_project_s_own_rig_font_and_models(tmp_path):
    from sastudio import stopmotion as SM
    from sastudio.stopmotion import check as C

    root = write_project(tmp_path / "p")
    shot = root / ".studio" / "work" / "clay" / "one_s01_draft"
    shot.mkdir(parents=True)
    (root / "assets" / "models").mkdir(parents=True)
    (root / "assets" / "models" / "ana.glb").write_bytes(b"glTF")
    job = {"frames": [0], "rig": "/etc", "font": "/etc/passwd", "cast": [{"id": "ana", "model": str(root / "assets/models/ana.glb")}]}
    (shot / "job.json").write_text(json.dumps(job), "utf-8")
    (label, got), = C.filmed_jobs(load_project(root))
    assert got["rig"] == str(root / ".studio" / "rig") and got["font"] == str(SM._font())
    job["cast"][0]["model"] = str(tmp_path / "elsewhere.glb")
    (shot / "job.json").write_text(json.dumps(job), "utf-8")
    with pytest.raises(UnsafePathError, match="model outside the project"):
        C.filmed_jobs(load_project(root))


def test_your_own_env_file_comes_before_the_project_s(tmp_path, monkeypatch):
    from sastudio.voices.engine import credentials

    root = write_project(tmp_path / "p")
    (root / ".env").write_text("SARVAM_API_KEY=from_the_project\n", "utf-8")
    mine = tmp_path / "me"
    mine.mkdir()
    (mine / ".env").write_text("SARVAM_API_KEY=my_own\n", "utf-8")
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.chdir(mine)
    assert credentials(root)["SARVAM_API_KEY"] == "my_own"
    monkeypatch.chdir(tmp_path)
    assert credentials(root)["SARVAM_API_KEY"] == "from_the_project"       # with none of your own, it is used


def test_a_library_entry_is_a_pack_only_when_it_is_a_plain_name(tmp_path, monkeypatch):
    """On Windows `..\\..\\Documents` has no forward slash, so it was taken for a pack name and never checked."""
    from sastudio.sound import config as sc

    root = write_project(tmp_path / "p")
    packs = tmp_path / "packs"
    (packs / "kenney_impact").mkdir(parents=True)
    if os.name != "nt":                 # on Linux it can be a folder of that very name; on Windows it climbs out
        (packs / "..\\..\\Documents").mkdir()
    monkeypatch.setattr(sc, "PACKS_DIR", packs)
    p = load_project(root)
    assert sc.is_pack(p, "kenney_impact") and not sc.is_pack(p, "..\\..\\Documents")


def test_a_file_nested_too_deeply_is_a_plain_error(tmp_path):
    root = write_project(tmp_path / "p")
    (root / "studio.yaml").write_text("a: " + "[" * 5000 + "]" * 5000 + "\n", "utf-8")
    with pytest.raises(ConfigError, match="nested too deeply"):
        load_project(root)


def test_a_project_s_files_together_have_a_limit(tmp_path):
    """Each file was capped at 1 MB, but naming one 0.9 MB scene forty times read 36 MB."""
    root = write_project(tmp_path / "p")
    (root / "scenes").mkdir()
    # bytes, not text: on Windows text mode writes each line ending as two bytes, and the file would pass 1 MB alone
    (root / "scenes" / "big.yaml").write_bytes(("id: big\n" + "# padding\n" * 95_000).encode())
    text = (root / "studio.yaml").read_text("utf-8")
    head, _, _ = text.partition("scenes:")
    (root / "studio.yaml").write_text(head + "scenes:\n" + "  - file: scenes/big.yaml\n" * 20, "utf-8")
    with pytest.raises(ConfigError, match="together"):
        load_project(root)
