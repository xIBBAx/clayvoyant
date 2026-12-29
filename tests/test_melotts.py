"""Offline Indian English. Neither sherpa-onnx nor any voice files are needed here."""

import hashlib
import io
import json
import sys
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from sastudio import doctor
from sastudio.cli import main
from sastudio.errors import ConfigError, ProviderError
from sastudio.project import VoiceSpec, errors, load_project
from sastudio.voices import melotts
from sastudio.voices.base import Utterance
from sastudio.voices.engine import build_plan, cache_key, generate
from sastudio.voices.registry import FREE_PROVIDERS, get_provider

from .conftest import FakeTransport, write_project


def _request(lang="en-IN", text="Hello.", **options):
    utt = Utterance("greeting", "start", lang, "ana", None, override=text)
    return get_provider("melotts").prepare(utt, VoiceSpec("melotts", **options), None)


@pytest.fixture
def pack(tmp_path, monkeypatch):
    """Small stand-ins with known identities. A real model is never opened by a test."""
    folder = tmp_path / "English files"
    folder.mkdir()
    files = {}
    for name in ("model.onnx", "tokens.txt", "lexicon.txt"):
        data = name.encode()
        (folder / name).write_bytes(data)
        digest = (hashlib.sha256(data) if name == "model.onnx"
                  else hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False))
        files[name] = (len(data), digest.hexdigest())
    monkeypatch.setattr(melotts, "FILES", files)
    monkeypatch.setenv("SASTUDIO_MELOTTS_DIR", str(folder))
    return folder


@pytest.fixture
def runtime(pack, monkeypatch):
    engine = Mock(num_speakers=5)
    engine.generate.return_value = SimpleNamespace(sample_rate=44100, samples=0.3 * np.sin(np.arange(22050) / 10))
    fake = SimpleNamespace(
        OfflineTtsVitsModelConfig=SimpleNamespace,
        OfflineTtsModelConfig=SimpleNamespace,
        OfflineTtsConfig=lambda model: SimpleNamespace(model=model, validate=lambda: True),
        OfflineTts=Mock(return_value=engine),
    )
    monkeypatch.setitem(sys.modules, "sherpa_onnx", fake)
    melotts._load.cache_clear()
    yield fake
    melotts._load.cache_clear()


@pytest.mark.parametrize("lang, speaker, sid", [
    ("en-IN", "EN_INDIA", 2), ("en-GB", "EN-BR", 1), ("en-US", "EN-US", 0),
    ("en-AU", "EN-AU", 3), ("en", "EN-Default", 4),
])
def test_english_uses_the_stock_speaker_for_its_accent(lang, speaker, sid):
    req = _request(lang)
    assert req.fields["speaker"] == speaker and req.fields["sid"] == sid
    assert req.fields["language"] == lang and req.fields["speed"] == 1
    assert req.characters == 0 and get_provider(req.provider).key_env is None
    assert "melotts" in FREE_PROVIDERS and "sarvam" not in FREE_PROVIDERS and "elevenlabs" not in FREE_PROVIDERS


def test_changing_the_voice_speed_or_export_makes_a_new_take(monkeypatch):
    def key(**kwargs):
        return cache_key(_request(**kwargs), "en-IN")

    initial = key()
    assert initial == key(speaker="EN_INDIA", settings={"speed": 1})
    assert len({initial, key(speaker="EN-US"), key(settings={"speed": 0.9}), key(text="Goodbye.")}) == 4
    monkeypatch.setattr(melotts, "REVISION", "another export")
    assert key() != initial


@pytest.mark.parametrize("options", [
    {"speaker": "../somewhere"}, {"speaker": "2"}, {"voice_id": "personal"}, {"model": "other"},
    {"settings": {"reference": "voice.wav"}}, {"settings": {"speed": True}}, {"settings": {"speed": "1"}},
    {"settings": {"speed": 0.49}}, {"settings": {"speed": 2.01}}, {"settings": {"speed": float("nan")}},
])
def test_unknown_voices_and_settings_are_refused_even_on_an_override(options):
    assert get_provider("melotts").validate(VoiceSpec("melotts", **options), "en-IN")
    with pytest.raises(ProviderError):
        _request(**options)


@pytest.mark.parametrize("text", ["Call 1930.", "The price is ₹ ten.", "Please stop अब.", "..."])
def test_a_number_or_another_script_cannot_disappear_from_the_line(text):
    with pytest.raises(ProviderError, match="greeting") as exc:
        _request(text=text)
    assert "spoken.en-IN" in exc.value.hint


def test_indian_english_can_change_without_changing_either_hindi_film(capsys):
    example = Path(__file__).resolve().parents[1] / "examples" / "nineteen-thirty"
    assert main(["voices", "plan", str(example), "--lang", "en-IN"]) == 0
    assert "en-IN read as en-GB" in capsys.readouterr().out
    assert main(["voices", "plan", str(example), "--lang", "en-IN", "--voices", "melotts"]) == 0
    assert "en-IN: EN_INDIA" in capsys.readouterr().out
    project = load_project(example)
    before = [it.key for it in build_plan(project, ["hi-IN"]).items]
    for character in project.characters.values():
        character.voice["languages"]["en-IN"] = {"provider": "melotts"}
    plan = build_plan(project)
    english = [it.req for it in plan.items if it.utt.language == "en-IN"]
    assert english and all(req.provider == "melotts" and req.fields["sid"] == 2 for req in english)
    assert [it.key for it in plan.items if it.utt.language == "hi-IN"] == before
    assert len(plan.items) == len(english) + len(before)  # hi-Latn shares the Hindi audio
    with pytest.raises(ProviderError, match="hi-IN"):
        build_plan(project, ["hi-Latn"], fallback_provider="melotts")


@pytest.mark.parametrize("provider", ["kokoro", "melotts"])
def test_a_cast_override_cannot_read_spanish_as_english(project_dir, provider, capsys):
    path = project_dir / "studio.yaml"
    path.write_text(path.read_text("utf-8").replace("en-IN", "es-ES").replace("Thanks,", "Gracias,"), "utf-8")
    for action in ("plan", "generate"):
        assert main(["voices", action, str(project_dir), "--lang", "es-ES", "--voices", provider]) != 0
        assert "es-ES" in capsys.readouterr().err
    assert not (project_dir / ".studio" / "ledger.jsonl").exists()


def test_the_cast_can_try_indian_english_without_changing_the_project(tmp_path, runtime, capsys):
    root = write_project(tmp_path / "p", dev_provider="sarvam", dev_extra=", speaker: priya")
    path = root / "studio.yaml"
    text = path.read_text("utf-8").replace("providers:", "providers:\n    melotts: { settings: { speed: 0.9 } }")
    path.write_text(text, "utf-8")
    args = [str(root), "--lang", "en-IN", "--scenes", "one", "--voices", "melotts"]
    assert main(["voices", "plan", *args]) == 0
    output = capsys.readouterr().out
    assert "en-IN: EN_INDIA" in output and "2 to generate, free" in output
    runtime.OfflineTts.assert_not_called()
    assert main(["voices", "generate", *args]) == 0
    calls = runtime.OfflineTts.return_value.generate.call_args_list
    assert len(calls) == 2 and all(c.kwargs == {"sid": 2, "speed": 0.9} for c in calls)
    assert path.read_text("utf-8") == text
    ledger = [json.loads(row) for row in (root / ".studio" / "ledger.jsonl").read_text("utf-8").splitlines()]
    assert all(row["provider"] == "melotts" and not row["counted"] for row in ledger)
    assert main(["voices", "plan", *args]) == 0
    assert "2 cached, 0 to generate" in capsys.readouterr().out
    assert main(["voices", "plan", str(root), "--lang", "en-AU", "--voices", "melotts"]) != 0
    assert "no en-AU text" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["voices", "generate", str(root), "--voices", "sarvam"])


def test_a_project_can_set_pronunciation_and_speed_but_cannot_point_to_a_model(project_dir, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "sherpa_onnx", None)
    file = project_dir / "studio.yaml"
    text = file.read_text("utf-8").replace("provider: offline, settings: { rate: 200 }", "provider: melotts")
    text = text.replace("name: Dev", "name: Dev\n    pronunciation: { melotts: { text: Dave } }")
    text = text.replace("providers:", "providers:\n    melotts: { settings: { speed: 0.9 } }")
    file.write_text(text, "utf-8")
    project = load_project(project_dir)
    assert not errors(project.issues)
    req = build_plan(project).items[0].req
    assert req.text == "Hello Dave, check the device." and req.fields["speed"] == 0.9
    assert main(["voices", "plan", str(project_dir)]) == 0
    output = capsys.readouterr().out
    assert "melotts: 2 lines" in output and "no price" not in output
    file.write_text(text.replace("settings: { speed: 0.9 }", "model_dir: bad"), "utf-8")
    with pytest.raises(ConfigError, match="model_dir"):
        load_project(project_dir)


def test_a_missing_runtime_only_blocks_uncached_generation(tmp_path, monkeypatch):
    root = write_project(tmp_path / "p", dev_provider="melotts")
    monkeypatch.setitem(sys.modules, "sherpa_onnx", None)
    monkeypatch.setenv("SASTUDIO_MELOTTS_DIR", str(tmp_path))
    project = load_project(root)
    plan = build_plan(project)
    with pytest.raises(ProviderError, match="sherpa-onnx"):
        generate(project, plan, transport=FakeTransport([]))
    assert not plan.items[1].path.exists()
    assert any(check.status == "fail" and "sherpa-onnx" in check.detail for check in doctor.voice_checks(root))


def test_an_indian_english_take_does_not_send_a_paid_neighbours_line(tmp_path, runtime):
    root = write_project(tmp_path / "p", dev_provider="sarvam", dev_extra=", speaker: priya")
    project = load_project(root)
    project.characters["ana"].voice = {"provider": "melotts"}
    transport = FakeTransport([])
    plan = build_plan(project)
    report = generate(project, plan, transport=transport)
    assert report.generated == 2 and report.skipped_paid == 1
    assert not report.characters_billed and not transport.calls
    assert not plan.items[1].path.exists()
    assert runtime.OfflineTts.return_value.generate.call_count == 2


@pytest.mark.parametrize("name", ["model.onnx", "lexicon.txt", "tokens.txt"])
def test_wrong_files_are_refused_before_the_runtime_reads_them(name, pack, runtime):
    (pack / name).write_bytes(b"x" * len(name))
    with pytest.raises(ProviderError, match="does not match"):
        get_provider("melotts").synthesize(_request(), key=None, transport=FakeTransport([]), timeout=1)
    runtime.OfflineTts.assert_not_called()


def test_doctor_checks_the_same_local_files_without_loading_a_voice(tmp_path, pack, monkeypatch):
    root = write_project(tmp_path / "p", dev_provider="melotts")
    monkeypatch.setattr(doctor, "_has_module", lambda name: name == "sherpa_onnx")

    def check():
        return next(c for c in doctor.voice_checks(root) if "melotts" in c.name)

    assert check().status == "ok"
    (pack / "lexicon.txt").unlink()
    assert check().status == "fail" and "lexicon.txt" in check().detail
    monkeypatch.setenv("SASTUDIO_MELOTTS_DIR", "project-relative")
    assert "absolute path" in check().detail


def test_the_cpu_speaks_locally_once_and_the_cache_replays_without_any_runtime(tmp_path, pack, runtime, monkeypatch):
    root = write_project(tmp_path / "p", dev_provider="melotts", dev_extra=", settings: { speed: 0.8 }")
    project = load_project(root)
    project.scenes[0].lines[1].spoken["en-IN"] = "Hello there."
    transport = FakeTransport([])
    plan = build_plan(project)
    report = generate(project, plan, transport=transport)
    assert report.generated == 3 and report.characters_billed == report.requests == 0 and not transport.calls
    model = runtime.OfflineTts.call_args.args[0].model
    assert model.provider == "cpu" and model.num_threads == 2
    assert model.vits.model == str(pack / "model.onnx")
    assert model.vits.tokens == str(pack / "tokens.txt") and model.vits.lexicon == str(pack / "lexicon.txt")
    runtime.OfflineTts.return_value.generate.assert_called_once_with("hello there.", sid=2, speed=0.8)
    take = plan.items[1].path
    meta = json.loads(take.with_suffix(".json").read_text("utf-8"))
    assert meta["seconds"] == 0.5 and meta["fields"]["speaker"] == "EN_INDIA"
    assert "phonemes" not in meta and str(pack) not in json.dumps(meta)
    with wave.open(str(take)) as w:
        assert (w.getsampwidth(), w.getnchannels(), w.getframerate()) == (2, 1, 44100)
    melotts._load.cache_clear()
    monkeypatch.setitem(sys.modules, "sherpa_onnx", None)
    (pack / "model.onnx").unlink()
    again = generate(project, build_plan(project), transport=transport)
    assert again.reused == 3 and again.generated == 0 and not transport.calls


def test_the_voice_returns_pcm_without_inventing_phonemes(runtime):
    runtime.OfflineTts.return_value.generate.return_value.samples = [-1.5, 0.0, 1.5] * 1000
    audio = get_provider("melotts").synthesize(_request(), key=None, transport=FakeTransport([]), timeout=1)
    with wave.open(io.BytesIO(audio.data)) as w:
        assert np.frombuffer(w.readframes(3), dtype="<i2").tolist() == [-32767, 0, 32767]
    assert audio.marks is None


@pytest.mark.parametrize("samples", [[], [0] * 4410, [1e-12] * 4410, [1], [np.nan], [np.inf], [[0.2], [0.1]]])
def test_bad_output_is_refused(runtime, samples):
    runtime.OfflineTts.return_value.generate.return_value.samples = samples
    with pytest.raises(ProviderError):
        get_provider("melotts").synthesize(_request(), key=None, transport=FakeTransport([]), timeout=1)


def test_a_different_model_cannot_substitute_its_first_speaker(runtime):
    runtime.OfflineTts.return_value.num_speakers = 1
    with pytest.raises(ProviderError, match="five-speaker"):
        get_provider("melotts").synthesize(_request(), key=None, transport=FakeTransport([]), timeout=1)
    runtime.OfflineTts.return_value.generate.assert_not_called()


def test_an_incompatible_runtime_stops_before_loading_a_voice(runtime):
    runtime.OfflineTtsConfig = lambda model: SimpleNamespace(validate=lambda: False)
    with pytest.raises(ProviderError, match="sherpa-onnx"):
        get_provider("melotts").synthesize(_request(), key=None, transport=FakeTransport([]), timeout=1)
    runtime.OfflineTts.assert_not_called()


def test_the_runtime_cannot_return_audio_at_an_unexpected_rate(runtime):
    runtime.OfflineTts.return_value.generate.return_value.sample_rate = 22050
    with pytest.raises(ProviderError, match="44,100"):
        get_provider("melotts").synthesize(_request(), key=None, transport=FakeTransport([]), timeout=1)


def test_a_failed_local_voice_names_the_line_and_leaves_no_take(tmp_path, runtime):
    root = write_project(tmp_path / "p", dev_provider="melotts")
    project = load_project(root)
    plan = build_plan(project)
    runtime.OfflineTts.return_value.generate.side_effect = RuntimeError("native error")
    with pytest.raises(ProviderError, match="melotts failed on l2"):
        generate(project, plan, transport=FakeTransport([]))
    assert not plan.items[1].path.exists() and not (root / ".studio" / "voices.lock").exists()
    runtime.OfflineTts.return_value.generate.assert_called_once()


@pytest.mark.ffmpeg
def test_one_english_scene_renders_with_a_free_cast_override(project_dir, runtime):
    assert main(["render", str(project_dir), "--lang", "en-IN", "--scenes", "one",
                 "--renderer", "cards", "--voices", "melotts", "--jobs", "1"]) == 0
    runtime.OfflineTts.assert_called_once()
    calls = runtime.OfflineTts.return_value.generate.call_args_list
    assert [c.kwargs["sid"] for c in calls] == [2, 2]
    assert calls[1].args[0] == "report to security at example dot com."
    out = project_dir / "build" / "en-IN"
    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert manifest["voices"] == {"lines_by_provider": {"melotts": 2}, "placeholder_lines": []}
    assert manifest["probe"]["video_frames"] > 0 and manifest["probe"]["audio_seconds"] > 0
    assert "security@example.com" in next(out.glob("*.srt")).read_text("utf-8")
