"""Indian English from the Indic Tiny voice. Everything here runs without ONNX Runtime and without the model, except the
last test, which speaks with the real one where it is installed."""

import hashlib
import io
import json
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from sastudio import doctor, lipsync
from sastudio.cli import main
from sastudio.errors import ConfigError, ProviderError
from sastudio.project import VoiceSpec, errors, load_project
from sastudio.voices import indic_tiny
from sastudio.voices.base import Utterance
from sastudio.voices.engine import build_plan, cache_key, generate
from sastudio.voices.registry import FREE_PROVIDERS, get_provider

from .conftest import FakeTransport, write_project

HELD, BLANK = 6, 1      # frames the stand-in model holds a letter, and the blank around it


def _utt(text="Hello.", lang="en-IN", who="ana"):
    return Utterance("greeting", "start", lang, who, None, override=text)


def _request(text="Hello.", lang="en-IN", who="ana", genders=None, **options):
    return get_provider("indic-tiny", {"_genders": genders or {}}).prepare(_utt(text, lang, who), VoiceSpec("indic-tiny", **options), None)


def _say(req):
    return get_provider("indic-tiny").synthesize(req, key=None, transport=FakeTransport([]), timeout=1)


class StandIn:
    """ONNX Runtime with graphs that take and return what the real ones do (names, types and shapes from the release's
    onnx_manifest.json), and a steady tone for a voice."""

    def __init__(self, level=0.3):
        self.level, self.opened, self.asked, self.options = level, [], [], []

    def SessionOptions(self):       # the runtime's own names
        self.options.append(SimpleNamespace())
        return self.options[-1]

    def InferenceSession(self, path, options, providers):
        assert providers == ["CPUExecutionProvider"]
        self.opened.append(path)
        return SimpleNamespace(run=getattr(self, "_" + Path(path).stem))

    def _text_encoder(self, _names, feeds):
        assert set(feeds) == {"tokens", "token_lengths", "language", "speaker", "style"}
        assert all(v.dtype == np.int64 for v in feeds.values())
        ids = feeds["tokens"]
        assert ids.shape == (1, feeds["token_lengths"][0]) and ids.min() == 0 and ids.max() < 79 and not ids[0, ::2].any()
        self.asked.append(("".join(indic_tiny.LETTERS[i - 2] for i in ids[0, 1::2]), int(feeds["speaker"][0])))
        held = np.where(ids > 0, HELD, BLANK) - 0.5         # the model rounds up
        return np.zeros((1, 100, ids.shape[1]), np.float32), np.log(held)[None].astype(np.float32), np.zeros((1, 112), np.float32)

    def _flow_decoder(self, _names, feeds):
        shape = feeds["x"].shape
        assert set(feeds) == {"x", "mask", "mu", "t", "cond"} and all(v.dtype == np.float32 for v in feeds.values())
        assert shape[2] % 2 == 0 and feeds["mu"].shape == shape and feeds["mask"].shape == (1, 1, shape[2])
        assert feeds["t"].shape == (1,) and 0 <= feeds["t"][0] < 1
        return [np.zeros_like(feeds["x"])]

    def _vocoder(self, _names, feeds):
        assert set(feeds) == {"mel"} and feeds["mel"].dtype == np.float32 and feeds["mel"].shape[:2] == (1, 100)
        real = np.zeros((1, 513, feeds["mel"].shape[2]), np.float32)
        real[0, 20] = self.level * 1024     # the Hann window halves it, and so does its mirror image
        return real, np.zeros_like(real)


@pytest.fixture
def pack(tmp_path, monkeypatch):
    """Small stand-ins with known checksums. No test opens a real model but the last."""
    folder = tmp_path / "voice files"
    folder.mkdir()
    files = {}
    for name, (path, _sha, _size) in indic_tiny.FILES.items():
        (folder / name).write_bytes(name.encode())
        files[name] = (path, hashlib.sha256(name.encode()).hexdigest(), len(name))
    monkeypatch.setattr(indic_tiny, "FILES", files)
    monkeypatch.setenv("SASTUDIO_INDIC_TINY_DIR", str(folder))
    return folder


@pytest.fixture
def runtime(pack, monkeypatch):
    fake = StandIn()
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    indic_tiny._load.cache_clear()
    yield fake
    indic_tiny._load.cache_clear()


# ------------------------------------------------------------------------------------------------ who speaks
def test_each_person_gets_an_indian_voice_of_their_own_gender():
    genders = {"asha": "feminine", "kabir": "masculine"}
    assert _request(who="asha", genders=genders).fields["voice"] == "female"
    assert _request(who="kabir", genders=genders).fields["voice"] == "male"
    assert _request(who="kabir", genders=genders, speaker="female").fields["voice"] == "female"    # the project's choice wins
    assert _request(who="robin").fields["voice"] == _request(who="robin").fields["voice"] in indic_tiny.VOICES
    req = _request(lang="en-GB")
    assert req.fields["accent"] == "en-IN" and req.characters == 0
    assert "indic-tiny" in FREE_PROVIDERS and "sarvam" not in FREE_PROVIDERS and "elevenlabs" not in FREE_PROVIDERS


def test_changing_the_voice_the_words_or_the_model_makes_a_new_take(monkeypatch):
    def key(**kwargs):
        return cache_key(_request(**kwargs), "en-IN")

    first = key(speaker="female")
    assert first == key(speaker="female", settings={"speed": 1}) == key(speaker="female", genders={"ana": "masculine"})
    assert len({first, key(speaker="male"), key(speaker="female", settings={"speed": 0.9}), key(speaker="female", text="Bye.")}) == 4
    monkeypatch.setattr(indic_tiny, "REVISION", "another release")
    assert key(speaker="female") != first


@pytest.mark.parametrize("options", [
    {"speaker": "../somewhere"}, {"speaker": "bf_emma"}, {"voice_id": "personal"}, {"model": "other"},
    {"settings": {"reference": "voice.wav"}}, {"settings": {"speed": True}}, {"settings": {"speed": "1"}},
    {"settings": {"speed": 0.49}}, {"settings": {"speed": 2.01}}, {"settings": {"speed": float("nan")}},
])
def test_unknown_voices_and_settings_are_refused(options):
    assert get_provider("indic-tiny").validate(VoiceSpec("indic-tiny", **options), "en-IN")


# ------------------------------------------------------------------------------------------------ what is said
@pytest.mark.parametrize("written, read", [
    ("Your ID, please. The IT desk needs it.", "Your I D, please. The I T desk needs it."),
    ("Your OTPs and your PIN are yours.", "Your O T Ps and your pin are yours."),
    ("Pay by U P I. Check your KYC and PAN.", "Pay by U P I. Check your K why C and PAN."),
    ("Do NOT share it. NEVER.", "Do not share it. never."),
    ("UIDAI, RBI and HDFC do not call. This is URGENT.", "U I D A I, R B I and H D F C do not call. This is urgent."),
    ("Dr. Rao and Mrs. Iyer.", "Doctor Rao and Missus Iyer."),
    ("An A.I. voice from the U.K. called.", "An A I voice from the U K called."),
    ("It says \u2018Verify now\u2019 \u2014 don\u2019t!", "It says 'Verify now', don't!"),
    ("Wait\u2026 what?\nTerms & conditions", "Wait. what? Terms and conditions"),
    ("One-time codes - all of them \u2013 are yours\u2014only yours.", "One-time codes, all of them, are yours, only yours."),
    ("I am here. A man is not.", "I am here. A man is not."),
])
def test_initials_titles_and_marks_are_read_as_people_say_them(written, read):
    assert _request(written).text == read


@pytest.mark.parametrize("text", ["Call 1930.", "The price is \u20b9 ten.", "Please stop \u0905\u092c.", "50% off", "..."])
def test_a_number_or_another_script_cannot_disappear_from_the_line(text):
    with pytest.raises(ProviderError, match="greeting"):
        _request(text)


def test_a_very_long_sentence_is_divided_at_a_comma_and_loses_no_word():
    text = "the caller says he is from the bank, " * 20 + "and he is not."
    parts = indic_tiny.sentences(text)
    assert all(len(p) <= indic_tiny.LONGEST for p in parts) and " ".join(parts) == text
    assert all(p.endswith(",") for p in parts[:-1])
    assert indic_tiny.sentences("x" * 600) == ["x" * 250, "x" * 250, "x" * 100]


# ------------------------------------------------------------------------------------------------ in a project
def test_indian_english_can_change_without_changing_either_hindi_film(capsys):
    example = Path(__file__).resolve().parents[1] / "examples" / "nineteen-thirty"
    assert main(["voices", "plan", str(example), "--lang", "en-IN"]) == 0
    assert "en-IN read as en-GB" in capsys.readouterr().out
    assert main(["voices", "plan", str(example), "--lang", "en-IN", "--voices", "indic-tiny"]) == 0
    assert "en-IN: female, male" in capsys.readouterr().out
    project = load_project(example)
    before = [it.key for it in build_plan(project, ["hi-IN"]).items]
    for character in project.characters.values():
        character.voice["languages"]["en-IN"] = {"provider": "indic-tiny"}
    plan = build_plan(project)
    english = [it.req for it in plan.items if it.utt.language == "en-IN"]
    assert english and {req.provider for req in english} == {"indic-tiny"}
    assert [it.key for it in plan.items if it.utt.language == "hi-IN"] == before
    assert len(plan.items) == len(english) + len(before)        # hi-Latn shares the Hindi audio
    with pytest.raises(ProviderError, match="hi-IN"):
        build_plan(project, ["hi-Latn"], fallback_provider="indic-tiny")


@pytest.mark.parametrize("provider", ["kokoro", "indic-tiny"])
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
    text = path.read_text("utf-8").replace("providers:", "providers:\n    indic-tiny: { settings: { speed: 0.9 } }")
    path.write_text(text, "utf-8")
    args = [str(root), "--lang", "en-IN", "--scenes", "one", "--voices", "indic-tiny"]
    assert main(["voices", "plan", *args]) == 0
    output = capsys.readouterr().out
    assert "en-IN: female, male" in output and "2 to generate, free" in output
    assert not runtime.opened
    assert main(["voices", "generate", *args]) == 0
    assert runtime.asked == [("Hello Dev, check the device.", 0), ("Report to security at example dot com.", 1)]
    assert path.read_text("utf-8") == text
    ledger = [json.loads(row) for row in (root / ".studio" / "ledger.jsonl").read_text("utf-8").splitlines()]
    assert all(row["provider"] == "indic-tiny" and not row["counted"] for row in ledger)
    assert main(["voices", "plan", *args]) == 0
    assert "2 cached, 0 to generate" in capsys.readouterr().out
    assert main(["voices", "plan", str(root), "--lang", "en-AU", "--voices", "indic-tiny"]) != 0
    assert "no en-AU text" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["voices", "generate", str(root), "--voices", "sarvam"])


def test_a_project_can_set_pronunciation_and_speed_but_cannot_point_to_a_model(project_dir):
    file = project_dir / "studio.yaml"
    text = file.read_text("utf-8").replace("provider: offline, settings: { rate: 200 }", "provider: indic-tiny")
    text = text.replace("name: Dev", "name: Dev\n    pronunciation: { indic-tiny: { text: Dave } }")
    text = text.replace("providers:", "providers:\n    indic-tiny: { settings: { speed: 0.9 } }")
    file.write_text(text, "utf-8")
    project = load_project(project_dir)
    assert not errors(project.issues)
    req = build_plan(project).items[0].req
    assert req.text == "Hello Dave, check the device." and req.fields["speed"] == 0.9
    file.write_text(text.replace("settings: { speed: 0.9 }", "model_dir: bad"), "utf-8")
    with pytest.raises(ConfigError, match="model_dir"):
        load_project(project_dir)


def test_an_indian_english_take_does_not_send_a_paid_neighbours_line(tmp_path, runtime):
    root = write_project(tmp_path / "p", dev_provider="sarvam", dev_extra=", speaker: priya")
    project = load_project(root)
    project.characters["ana"].voice = {"provider": "indic-tiny"}
    transport = FakeTransport([])
    plan = build_plan(project)
    report = generate(project, plan, transport=transport)
    assert report.generated == 2 and report.skipped_paid == 1
    assert not report.characters_billed and not transport.calls and not plan.items[1].path.exists()


# ------------------------------------------------------------------------------------------------ the sound
def test_the_cpu_speaks_once_and_the_cache_replays_without_the_model(tmp_path, pack, runtime, monkeypatch):
    root = write_project(tmp_path / "p", dev_provider="indic-tiny", dev_extra=", settings: { speed: 0.8 }")
    project = load_project(root)
    project.scenes[0].lines[1].spoken["en-IN"] = "Hello there. Stop."
    plan = build_plan(project)
    transport = FakeTransport([])
    report = generate(project, plan, transport=transport)
    assert report.generated == 3 and report.characters_billed == report.requests == 0 and not transport.calls
    assert runtime.asked == [("Hello there.", 1), ("Stop.", 1)]         # one sentence at a time, in Dev's voice
    assert [Path(p).name for p in runtime.opened] == list(indic_tiny.GRAPHS) and runtime.options[0].intra_op_num_threads == 2
    take = plan.items[1].path
    meta = json.loads(take.with_suffix(".json").read_text("utf-8"))
    assert meta["fields"]["voice"] == "male" and str(pack) not in json.dumps(meta)
    with wave.open(str(take)) as w:
        assert (w.getsampwidth(), w.getnchannels(), w.getframerate()) == (2, 1, 24000)
    indic_tiny._load.cache_clear()
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    (pack / "vocoder.onnx").unlink()
    again = generate(project, build_plan(project), transport=transport)
    assert again.reused == 3 and again.generated == 0 and not transport.calls


def test_the_same_line_is_the_same_take_and_speed_changes_its_length(runtime):
    req = _request("Keep the code to yourself.", speaker="male")
    first = _say(req)
    assert _say(req).data == first.data
    slow = _say(_request("Keep the code to yourself.", speaker="male", settings={"speed": 0.5}))
    assert slow.duration() == pytest.approx(2 * first.duration(), rel=0.02)


def test_the_mouth_follows_the_times_the_voice_reports(runtime):
    """The stand-in holds a letter for 6 frames of 10.67 ms and a blank for 1, at the woman's pace of 1.0319. A sound
    begins where the letter before it ends, in the blank between them; the first blank of all is silence."""
    text = "Papa, buy a phone."
    marks = _say(_request(text, speaker="female")).marks
    unit = 256 / 24000 * 1.0319
    assert [m[0] for m in marks] == ["p", "a", "p", "a", ",", "b", "u", "y", "a", "f", "o", "n", "."]    # ph is one sound
    for sound, i in (("p", 0), (",", 4), ("b", 5), (".", 17)):         # the lips close for "buy" in the space before it
        start = next(m[1] for m in marks if m[0] == sound)
        assert start == pytest.approx(max(i * (HELD + BLANK) * unit, 0.03), abs=0.002)
    assert marks[-1][2] == pytest.approx(len(text) * (HELD + BLANK) * unit, abs=0.002)
    cues = lipsync.cues_from_phonemes(marks)
    closed = [t for t, shape in cues if shape == "A"]
    assert closed == pytest.approx([m[1] for m in marks if m[0] in "pb"], abs=0.001)
    assert cues[-1][1] == "X" and any(shape == "X" for _t, shape in cues[:-1])      # at rest at the comma and the end


def test_the_mouths_clock_starts_where_the_take_is_first_heard(runtime, monkeypatch):
    """The film cuts the silence before a take. Lips closed for a "p" are silent, and are cut with it."""
    speak = indic_tiny._speak

    def slow_start(*args):
        samples, heard = speak(*args)
        samples[:2880] = 0.0        # 0.12 s of closed lips, with the letters going on
        return samples, heard

    monkeypatch.setattr(indic_tiny, "_speak", slow_start)
    marks = _say(_request("Papa, stop.", speaker="male")).marks
    assert marks[0][:2] == ["p", pytest.approx(0.12, abs=0.002)] and marks[1][1:] == [marks[0][1], pytest.approx(0.146, abs=0.002)]
    assert all(a <= b for _s, a, b in marks) and [m[1] for m in marks] == sorted(m[1] for m in marks)


def test_the_clock_runs_on_through_the_pause_between_sentences(runtime):
    one, both = (_say(_request(t, speaker="male")) for t in ("Stop.", "Stop. Think."))
    second = next(m for m in both.marks if m[0] == "θ")
    blank = BLANK * 256 / 24000 * 0.9777
    assert second[1] == pytest.approx(one.duration() + indic_tiny.PAUSE_S + blank, abs=0.002)
    assert both.marks[-1][2] <= both.duration() + 0.02


def test_a_loud_take_is_turned_down_and_not_clipped(runtime):
    runtime.level = 1.2         # the real model's loudest vowels do this
    with wave.open(io.BytesIO(_say(_request()).data)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2")
    assert np.abs(x).max() == 32767 and (np.abs(x) == 32767).mean() < 0.02         # clipping would flatten a third of them


@pytest.mark.parametrize("level", [0.0, float("nan"), float("inf")])
def test_a_take_with_no_usable_speech_is_refused(runtime, level):
    runtime.level = level
    with pytest.raises(ProviderError, match="no usable speech"), np.errstate(invalid="ignore"):
        _say(_request())


def test_a_failure_inside_the_model_names_the_line_and_leaves_no_take(tmp_path, runtime, monkeypatch):
    root = write_project(tmp_path / "p", dev_provider="indic-tiny")
    project = load_project(root)
    plan = build_plan(project)

    def broken(*_):
        raise RuntimeError("bad allocation")

    monkeypatch.setattr(runtime, "_vocoder", broken)
    with pytest.raises(ProviderError, match="indic-tiny failed on l2.*bad allocation"):
        generate(project, plan, transport=FakeTransport([]))
    assert not plan.items[1].path.exists() and not (root / ".studio" / "voices.lock").exists()


def test_letter_pairs_give_the_mouth_the_same_shape_as_the_spelling_does():
    assert set(lipsync._SPELLINGS) == set(lipsync._DIGRAPHS)
    for pair, phoneme in lipsync._SPELLINGS.items():
        assert lipsync._PHONEMES[phoneme] == lipsync._DIGRAPHS[pair], pair
    letters = [(c, i, i + 1) for i, c in enumerate("Name the one-time code, she's here.")]
    sounds = lipsync.sounds_from_letters(letters)
    assert "".join(s[0] for s in sounds) == "namθeontimcod,ʃesher."     # silent final e's, no rest at - or '
    assert sounds[2] == ["m", 2.0, 4.0]                                 # the silent e keeps the mouth where it was
    assert sounds[3] == ["θ", 4.0, 7.0]                                 # and the space belongs to the sound after it


# ------------------------------------------------------------------------------------------------ installing it
def test_a_missing_package_or_model_only_stops_lines_not_made_yet(tmp_path, monkeypatch):
    root = write_project(tmp_path / "p", dev_provider="indic-tiny")
    project = load_project(root)
    monkeypatch.setenv("SASTUDIO_INDIC_TINY_DIR", str(tmp_path / "nowhere"))
    indic_tiny._load.cache_clear()
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    with pytest.raises(ProviderError, match="onnxruntime"):
        generate(project, build_plan(project), transport=FakeTransport([]))
    monkeypatch.setitem(sys.modules, "onnxruntime", StandIn())
    with pytest.raises(ProviderError, match="not downloaded") as e:
        generate(project, build_plan(project), transport=FakeTransport([]))
    assert "sastudio voices install indic-tiny" in e.value.hint


@pytest.mark.parametrize("name", indic_tiny.GRAPHS)
def test_a_changed_model_file_is_refused_before_the_runtime_reads_any(name, pack, runtime):
    (pack / name).write_bytes(b"x" * len(name))
    with pytest.raises(ProviderError, match="SHA-256"):
        _say(_request())
    assert not runtime.opened


def test_a_runtime_too_old_for_the_model_says_so(pack, runtime, monkeypatch):
    def refuses(*_args, **_kwargs):
        raise RuntimeError("Unsupported model IR version: 10, max supported IR version: 9")

    monkeypatch.setattr(runtime, "InferenceSession", refuses)
    with pytest.raises(ProviderError, match="IR version") as e:
        _say(_request())
    assert "--upgrade onnxruntime" in e.value.hint


def test_doctor_checks_the_same_files_without_loading_a_voice(tmp_path, pack, runtime, monkeypatch):
    root = write_project(tmp_path / "p", dev_provider="indic-tiny")
    here = {"onnxruntime"}
    monkeypatch.setattr(doctor, "_has_module", lambda name: name in here)

    def check():
        return next(c for c in doctor.voice_checks(root) if "indic-tiny (dev)" in c.name)

    assert check().status == "ok"
    (pack / "vocoder.onnx").unlink()
    assert check().status == "fail" and "voices install indic-tiny" in check().fix
    here.clear()
    assert check().status == "fail" and "onnxruntime" in check().detail
    assert not runtime.opened


def test_the_model_files_are_pinned_to_one_release_by_checksum():
    assert set(indic_tiny.GRAPHS) < set(indic_tiny.FILES) and "LICENSE.md" in indic_tiny.FILES
    assert indic_tiny.SOURCE.startswith("https://huggingface.co/") and len(indic_tiny.REVISION) == 40
    assert indic_tiny.REVISION in indic_tiny.SOURCE and all(len(sha) == 64 for _path, sha, _size in indic_tiny.FILES.values())


def test_the_install_command_checks_each_file_before_it_takes_its_place(tmp_path, monkeypatch, capsys):
    release = {path: name.encode() for name, (path, _s, _n) in indic_tiny.FILES.items()}
    monkeypatch.setattr(indic_tiny, "FILES", {n: (p, hashlib.sha256(n.encode()).hexdigest(), len(n))
                                              for n, (p, _s, _z) in indic_tiny.FILES.items()})
    folder = tmp_path / "new" / "place"
    monkeypatch.setenv("SASTUDIO_INDIC_TINY_DIR", str(folder))
    asked = []

    def site(request, timeout):
        asked.append(request.full_url)
        body = release[request.full_url.removeprefix(indic_tiny.SOURCE)]
        if isinstance(body, Exception):
            raise body
        return io.BytesIO(body)

    monkeypatch.setattr(urllib.request, "urlopen", site)
    good, release["onnx/vocoder.onnx"] = release["onnx/vocoder.onnx"], b"altered on the way"
    assert main(["voices", "install", "indic-tiny"]) != 0
    assert "checksum" in capsys.readouterr().err
    assert sorted(p.name for p in folder.iterdir()) == ["flow_decoder.onnx", "text_encoder.onnx"]
    release["onnx/vocoder.onnx"] = urllib.error.URLError("no route to host")
    assert main(["voices", "install", "indic-tiny"]) != 0
    err = capsys.readouterr().err
    assert "no route to host" in err and "connection" in err
    release["onnx/vocoder.onnx"] = good
    asked.clear()
    assert main(["voices", "install", "indic-tiny"]) == 0
    assert [u.rsplit("/", 1)[1] for u in asked] == ["vocoder.onnx", "LICENSE.md"]       # what is here is not fetched again
    indic_tiny.verify_model(folder)
    assert main(["voices", "install", "nosuch"]) != 0 and "install indic-tiny" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------ in a film
@pytest.mark.ffmpeg
def test_a_film_with_the_voice_carries_the_credit_its_licence_asks_for(project_dir, runtime, capsys):
    args = ["render", str(project_dir), "--lang", "en-IN", "--scenes", "one", "--renderer", "cards", "--jobs", "1", "--voices"]
    assert main([*args, "indic-tiny"]) == 0
    assert [speaker for _text, speaker in runtime.asked] == [0, 1]
    assert indic_tiny.CREDIT in capsys.readouterr().out
    out = project_dir / "build" / "en-IN"
    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert manifest["voices"] == {"lines_by_provider": {"indic-tiny": 2}, "placeholder_lines": [], "credits": [indic_tiny.CREDIT]}
    assert manifest["probe"]["video_frames"] > 0 and manifest["probe"]["audio_seconds"] > 0
    assert "security@example.com" in next(out.glob("*.srt")).read_text("utf-8")
    assert main([*args, "offline"]) == 0
    assert json.loads((out / "manifest.json").read_text("utf-8"))["voices"]["credits"] == []


@pytest.mark.parametrize("speaker", sorted(indic_tiny.VOICES))
def test_the_real_voice_says_a_line_and_reports_when(speaker):
    pytest.importorskip("onnxruntime", reason="needs the voices extra: pip install -e '.[voices]'")
    try:
        indic_tiny.verify_model(indic_tiny.model_dir())
    except ProviderError:
        pytest.skip("the voice is not downloaded: sastudio voices install indic-tiny")
    audio = _say(_request("Yes, sir. Nobody from the bank will ask you for a code.", speaker=speaker))
    assert 2.5 < audio.duration() < 6
    with wave.open(io.BytesIO(audio.data)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
    assert 0.05 < np.sqrt((x ** 2).mean()) < 0.4
    assert "".join(m[0] for m in audio.marks).startswith("yes,sir.nobod")
    assert audio.duration() - 0.15 < audio.marks[-1][2] <= audio.duration()

    def loud(sound):
        parts = [x[int(a * 24000):int(b * 24000)] for s, a, b in audio.marks if s == sound]
        return np.sqrt(np.mean(np.concatenate(parts) ** 2))

    assert loud("o") > 4 * loud(".")        # its vowels are where it says they are, and its stops are silent
