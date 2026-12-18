"""A project from someone else may carry symbolic links. Nothing in it may send a write or a delete outside the project:
not the working folder (.studio), not the folder the films go to, not a model being replaced."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from sastudio import build, posters
from sastudio.cli import main
from sastudio.errors import UnsafePathError
from sastudio.project import load_project

from .conftest import write_project


def _link(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link, target_is_directory=target.is_dir())
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let a test make symbolic links")


def _victim(tmp_path: Path) -> Path:
    v = tmp_path / "victim"
    for sub in ("work", ".ssh", ".local"):
        (v / sub).mkdir(parents=True)
        (v / sub / "keep.txt").write_text("mine", "utf-8")
    return v


@pytest.mark.parametrize("where", [".studio", ".studio/cache/clay", ".studio/ledger.jsonl", "build/en-IN"])
def test_a_link_in_the_projects_own_folders_that_leads_outside_is_refused(tmp_path, where):
    """`clean` deleted the work folder of wherever `.studio` pointed; `clean --shots --yes` deleted every folder in
    what `.studio/cache/clay` pointed to; the ledger was appended to a linked file; a film was written through a linked
    language folder. Now the project is refused as it loads, by name, and nothing outside is touched."""
    root = write_project(tmp_path / "p")
    victim = _victim(tmp_path)
    _link(root / where, victim / "work" / "keep.txt" if where.endswith(".jsonl") else victim)
    with pytest.raises(UnsafePathError) as e:
        load_project(root)
    assert where.split("/")[-1] in e.value.message and "outside" in e.value.message and "Delete the link" in e.value.hint
    for args in (["clean", str(root)], ["clean", str(root), "--shots", "--all", "--yes"], ["validate", str(root)]):
        assert main(args) != 0
    assert sorted(p.name for p in victim.iterdir()) == [".local", ".ssh", "work"]
    assert all((victim / s / "keep.txt").read_text("utf-8") == "mine" for s in ("work", ".ssh", ".local"))


def test_links_that_stay_inside_the_project_are_fine(tmp_path):
    root = write_project(tmp_path / "p")
    (root / "elsewhere_inside").mkdir()
    _link(root / ".studio" / "cache", root / "elsewhere_inside")
    load_project(root)


def test_the_work_folder_is_never_deleted_through_a_link(tmp_path):
    """Even if a link appears after the project was loaded (clean is the last line of defence)."""
    root = write_project(tmp_path / "p")
    project = load_project(root)
    victim = _victim(tmp_path)
    _link(root / ".studio", victim)
    with pytest.raises(UnsafePathError):
        build.clean(project)
    assert (victim / "work" / "keep.txt").exists()


def test_posters_stay_inside_the_project(tmp_path):
    """`sastudio posters` joined `render.output` without checking it, and wrote outside the project even though
    `validate` called the same setting an error."""
    root = write_project(tmp_path / "p")
    f = root / "studio.yaml"
    f.write_text(f.read_text("utf-8").replace("  output: build", "  output: ../ESCAPED"), "utf-8")
    with pytest.raises(UnsafePathError):
        posters.make(load_project(root, check=False))
    assert not (tmp_path / "ESCAPED").exists()


def test_importing_a_model_replaces_a_link_instead_of_writing_through_it(tmp_path):
    from sastudio import models

    root = write_project(tmp_path / "p")
    outside = tmp_path / "bashrc"
    outside.write_text("mine", "utf-8")
    _link(root / "assets" / "models" / "ana.glb", outside)
    src = Path(__file__).parent / "data" / "rigged_figure.glb"
    dest, _ = models.import_model(root, src, "ana", "made by me")
    assert outside.read_text("utf-8") == "mine"
    assert not dest.is_symlink() and dest.read_bytes() == src.read_bytes()
    shutil.rmtree(root / "assets" / "models")
    _link(root / "assets" / "models", tmp_path)
    with pytest.raises(UnsafePathError):
        models.import_model(root, src, "ana", "made by me")
