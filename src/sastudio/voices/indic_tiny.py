"""Indic Tiny TTS: free Indian English, in a woman's and a man's voice, spoken by this computer.

A small open model by Sulabh Katiyar (weights under CC BY 4.0). It is not part of Clayvoyant:

    pip install "clayvoyant[voices]"         # ONNX Runtime comes with it
    sastudio voices install indic-tiny       # downloads the model once (91 MB)

No account and no key, on an ordinary CPU, many times faster than real time. The model reads letters, so it needs
no pronunciation program. It also decides how long to hold each letter, which gives the clay renderer real times for lip
sync. Its licence asks for a credit: `CREDIT`, which every film made with it carries in its manifest.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from functools import lru_cache
from pathlib import Path

from .. import lipsync
from ..errors import ProviderError
from .base import Audio, PreparedRequest, Provider, check_wav, pcm_to_wav
from .common import spoken_text

MODEL = "indic-tiny-tts-english"
REVISION = "c2b1dd7607a2198483a7373a4d861e6663cc1c7c"
SOURCE = f"https://huggingface.co/sulabhkatiyar/{MODEL}/resolve/{REVISION}/"
GRAPHS = ("text_encoder.onnx", "flow_decoder.onnx", "vocoder.onnx")
FILES = {  # name here: (path in the release, SHA-256, bytes). The licence is kept beside the weights it covers.
    "text_encoder.onnx": ("onnx/text_encoder.onnx",
                          "e2e6f4cac08a0b4f8a39e4306df42066930b90fbce27a70453aaa68f91c74873", 17_692_766),
    "flow_decoder.onnx": ("onnx/flow_decoder.onnx",
                          "5b6a911751f8dfd8e01feb05ae281c4bfde7cb6df2e90ae7870b3685dc582d05", 19_169_253),
    "vocoder.onnx": ("onnx/vocoder.onnx",
                     "44d36238a761750447038895ab194e2378f6f4ba2c2d089a4766fa52810ef353", 54_150_036),
    "LICENSE.md": ("LICENSE.md", "511ef4ee744fccfe21ed56c00d35870180638574fc313d4ad2db09ce7271a902", 5_270),
}
CREDIT = ("Voices: Indic Tiny TTS: Indian English by Sulabh Katiyar (huggingface.co/sulabhkatiyar/indic-tiny-tts-english), "
          "trained on the LIMMITS 2024 / SYSPIN corpus, Indian Institute of Science, Bangalore. "
          "Both CC BY 4.0 (creativecommons.org/licenses/by/4.0).")
SETUP = 'pip install "clayvoyant[voices]", then: sastudio voices install indic-tiny  (91 MB, once)'

# From the release's config.json, which describes exactly these files.
VOICES = {"female": (0, 1.0319), "male": (1, 0.9777)}      # speaker number, and that speaker's own pace
LETTERS = " !\"'(),-.:;?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyzàâèéïô"    # numbered from 2; 0 is a blank
MEL_MEAN, MEL_STD = -0.6874043567306062, 1.8015918237255453
RATE, HOP, FFT = 24_000, 256, 1024
STEPS, TEMPERATURE, PAUSE_S = 4, 0.667, 0.15
LONGEST = 250       # characters said in one breath; a longer sentence is divided at a comma
AUDIBLE = 10 ** (-50 / 20)      # -50 dB, the level audio.ffmpeg.prepare_line trims a take at

TITLES = {"Dr": "Doctor", "Mr": "Mister", "Mrs": "Missus", "Ms": "Miss", "Prof": "Professor", "Smt": "Shrimati"}
# Initials are said letter by letter. Two letters are clearer written as words: "K Y C" was heard as "KIC".
SPELL = {"W": "doubleyou", "Y": "why"}
# Capitals that are not initials: names said as a word, and short words written large for emphasis, which are read in
# small letters (as is PIN: in capitals it was heard as "pain"). Longer words in capitals ("URGENT") are taken for
# emphasis too, but for these three.
SAID_AS_WORDS = frozenset("OK SIM PAN VAT AIDS NASA ISRO SEBI NATO".split())
EMPHASIS = frozenset("""THE AND OR IF BUT SO OF TO IN ON AT BY FOR FROM WITH IS ARE WAS BE HAS HAVE HAD WILL DO NOT NO YES
    YOU YOUR MY ME WE OUR HE SHE HIS HER THEY THEM THIS THAT WHAT WHY HOW WHEN ALL ANY SOME ONE TWO NEW NOW BIG FREE OFF
    STOP HELP MUST NEXT OPEN CALL SCAM FAKE WAIT PIN""".split())
LONG_INITIALS = frozenset("UIDAI ICICI IRCTC".split())


def model_dir() -> Path:
    """Where the model is. Chosen on this computer only: a project cannot name a model for others to run."""
    folder = os.environ.get("SASTUDIO_INDIC_TINY_DIR")
    return Path(folder).expanduser() if folder else Path.home() / ".cache" / "sastudio" / "indic-tiny"


def _sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def verify_model(folder: Path) -> None:
    """Check that each graph is the one this adapter was written for, before ONNX Runtime opens it."""
    for name in GRAPHS:
        path = folder / name
        if not path.is_file():
            raise ProviderError("The Indic Tiny model is not downloaded yet.",
                                "Run: sastudio voices install indic-tiny  (91 MB, once)")
        if _sha256(path) != FILES[name][1]:
            raise ProviderError(f"{path} is not the Indic Tiny file it should be (its SHA-256 differs).",
                                "Run: sastudio voices install indic-tiny  (it fetches that file again)")


def install(log=print) -> Path:
    """Download the model (once). Each file is checked before it takes its place."""
    import urllib.error
    import urllib.request

    folder = model_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for name, (path, sha, size) in FILES.items():
        dst = folder / name
        if dst.is_file() and _sha256(dst) == sha:
            log(f"  {name}: already here")
            continue
        log(f"  {name}: downloading {f'{size / 1e6:.0f} MB ' if size > 1e6 else ''}from huggingface.co ...")
        part = dst.with_name(name + ".part")
        request = urllib.request.Request(SOURCE + path, headers={"User-Agent": "sastudio"})  # noqa: S310 (fixed https URL)
        try:
            with urllib.request.urlopen(request, timeout=120) as r, part.open("wb") as fh:  # noqa: S310
                shutil.copyfileobj(r, fh, 1 << 20)
            if _sha256(part) != sha:
                raise ProviderError(f"{name} did not match its expected checksum and was not installed.",
                                    "Try again; if it keeps failing the download is being altered on the way.")
            part.replace(dst)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise ProviderError(f"Could not download {name}: {getattr(e, 'reason', None) or e}.",
                                "Check your connection and run the same command again; finished files are kept.")
        finally:
            part.unlink(missing_ok=True)
    return folder


@lru_cache(maxsize=1)
def _load(folder: Path) -> list:
    try:
        import onnxruntime
    except ImportError:
        raise ProviderError("The indic-tiny voice needs the onnxruntime package.",
                            'Install it: pip install "clayvoyant[voices]"')
    verify_model(folder)
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 2        # on a 6-core laptop 3 are a tenth faster and 6 are slower
    try:
        return [onnxruntime.InferenceSession(str(folder / name), options, providers=["CPUExecutionProvider"])
                for name in GRAPHS]
    except Exception as e:  # noqa: BLE001 (its own exception types; most often a version older than the model)
        raise ProviderError(f"onnxruntime could not open the Indic Tiny model: {str(e)[:160]}",
                            "Update it: pip install --upgrade onnxruntime")


# --------------------------------------------------------------------------- what to say
def _initials(m: re.Match) -> str:
    word, plural = m.group(1), m.group(2) or ""
    long_word = len(word) > 4 and set(word) & set("AEIOU") and word not in LONG_INITIALS
    if word in SAID_AS_WORDS:
        return m.group(0)
    if word in EMPHASIS or long_word:
        return word.lower() + plural
    return " ".join(word) + plural


def readable(text: str) -> str:
    """The line as this model should read it: initials apart, titles in full, and only marks it was trained on."""
    text = re.sub(r"\s+[-–—]+\s+|—", ", ", text)        # a dash between words is a pause; one inside a word stays
    text = text.translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "&": " and "}))
    text = re.sub(r"…|\.{2,}", ".", text)
    text = re.sub(r"(?<![A-Za-z.])(?:[A-Z]\.){2,}(?![A-Za-z])", lambda m: m.group(0).replace(".", ""), text)     # A.I.
    text = re.sub(r"\b(" + "|".join(TITLES) + r")\.(?=\s)", lambda m: TITLES[m.group(1)], text)
    text = re.sub(r"(?<![A-Za-z'])([A-Z]{2,})('?s)?(?![A-Za-z'])", _initials, text)
    text = re.sub(r"(?<![A-Za-z'])[A-Z](?: [A-Z])+(?![a-z']{2})",
                  lambda m: " ".join(SPELL.get(c, c) for c in m.group(0).split(" ")), text)
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(r"\s+", " ", text)).strip()


def sentences(text: str) -> list[str]:
    out = []
    for part in re.split(r"(?<=[.?!])\s+", text):
        while len(part) > LONGEST:
            cut = max(part.rfind(",", 0, LONGEST) + 1, 0) or max(part.rfind(" ", 0, LONGEST), 0) or LONGEST
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        out.append(part)
    return [s for s in out if re.search(r"[^\W\d_]", s)]


# --------------------------------------------------------------------------- saying it
def _speak(sessions, sentence: str, voice: str, speed: float, noise):
    """One sentence as samples, and when each letter is heard, in seconds. The model reads a blank around every letter
    (symbol 2i+1 is letter i). A sound is formed in the blank before its letter: measured on real takes, the lips
    close there for m, b and p. So a letter lasts from the end of the letter before it to its own end."""
    import numpy as np

    encoder, decoder, vocoder = sessions
    speaker, pace = VOICES[voice]
    ids = np.zeros(2 * len(sentence) + 1, np.int64)
    ids[1::2] = [LETTERS.index(c) + 2 for c in sentence]

    def one(value):
        return np.array([value], np.int64)

    sounds, log_frames, cond = encoder.run(None, {"tokens": ids[None], "token_lengths": one(len(ids)), "language": one(0),
                                                  "speaker": one(speaker), "style": one(0)})
    ends = np.cumsum(np.ceil(np.exp(log_frames[0, 0])) * (pace / speed))
    frames = max(int(ends[-1]), 2)
    at = np.arange(frames + frames % 2)         # the decoder wants an even number of frames
    symbol = np.searchsorted(ends, at, side="right")
    mask = ((symbol < len(ends)) & (at < frames)).astype(np.float32)
    target = (sounds[0][:, np.minimum(symbol, len(ends) - 1)] * mask)[None].astype(np.float32)
    x = noise.standard_normal(target.shape, np.float32) * np.float32(TEMPERATURE)
    for step in range(STEPS):
        flow = decoder.run(None, {"x": x, "mask": mask[None, None], "mu": target,
                                  "t": np.array([step / STEPS], np.float32), "cond": cond})[0]
        x = x + flow / np.float32(STEPS)
    real, imag = vocoder.run(None, {"mel": (x[:, :, :frames] * MEL_STD + MEL_MEAN).astype(np.float32)})
    ends = ends * HOP / RATE
    starts = np.concatenate([ends[:1], ends[1:-2:2]])       # the first blank is silence
    return _waveform(real[0] + 1j * imag[0]), list(zip(sentence, starts, ends[1::2], strict=True))


def _waveform(spectrum):
    """The inverse short-time Fourier transform (Hann window, each frame centred on its sample)."""
    import numpy as np

    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(FFT) / FFT)
    pieces = (np.fft.irfft(spectrum, FFT, axis=0).T * window).reshape(-1, FFT // HOP, HOP)
    count, overlap = pieces.shape[:2]
    out, weight = np.zeros((count + overlap - 1, HOP)), np.zeros((count + overlap - 1, HOP))
    for k in range(overlap):
        out[k:k + count] += pieces[:, k]
        weight[k:k + count] += (window ** 2).reshape(overlap, HOP)[k]
    return (out.ravel()[FFT // 2:-FFT // 2] / weight.ravel()[FFT // 2:-FFT // 2]).astype(np.float32)


class IndicTinyProvider(Provider):
    name = "indic-tiny"
    billable = False
    credit = CREDIT

    def validate(self, spec, lang):
        out = []
        if lang.split("-")[0] != "en":
            out.append((f"The indic-tiny voice reads English only, not {lang}.", "Choose another provider for that language."))
        if spec.model is not None or spec.voice_id is not None:
            out.append(("The indic-tiny voice has no model or voice_id to choose.", "Set speaker to female or male."))
        if spec.speaker is not None and spec.speaker not in VOICES:
            out.append((f"'{spec.speaker}' is not an indic-tiny voice.", "The voices are female and male."))
        for key, value in spec.settings.items():
            if key != "speed":
                out.append((f"Unknown indic-tiny setting '{key}'.", "The only setting is speed."))
            elif isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.5 <= value <= 2.0:
                out.append(("indic-tiny speed must be 0.5..2.0.", None))
        return out

    def prepare(self, utt, spec, rules):
        text = readable(utt.override or spoken_text(utt.resolved, self.name, rules))
        if unknown := sorted({c for c in text if c not in LETTERS}):
            raise ProviderError(f"The indic-tiny voice cannot read {' '.join(unknown)} in line {utt.line_id} [{utt.language}].",
                                f"Write numbers and symbols as they are said, in English letters, under spoken.{utt.language}.")
        if not sentences(text):
            raise ProviderError(f"Line {utt.line_id} [{utt.language}] has no words for the indic-tiny voice to say.")
        gender = (self.config.get("_genders") or {}).get(utt.character_id)
        by_gender = {"feminine": "female", "masculine": "male"}.get((gender or "").lower())
        steady = sorted(VOICES)[hashlib.sha256(utt.character_id.encode()).digest()[0] % len(VOICES)]
        fields = {"model": MODEL, "revision": REVISION, "voice": spec.speaker or by_gender or steady, "accent": "en-IN",
                  "speed": float(spec.settings.get("speed", 1.0)), "language": utt.language}
        return PreparedRequest(self.name, text, fields, characters=0)

    def synthesize(self, req: PreparedRequest, *, key, transport, timeout) -> Audio:
        sessions = _load(model_dir())       # says what to install when the package or the model is missing
        import numpy as np

        noise = np.random.default_rng(0)    # the same line always gives the same take
        parts, letters, clock = [], [], 0.0
        try:
            for sentence in sentences(req.text):
                if parts:
                    parts.append(np.zeros(int(PAUSE_S * RATE), np.float32))
                    clock += PAUSE_S
                samples, timed = _speak(sessions, sentence, req.fields["voice"], req.fields["speed"], noise)
                letters += [(letter, clock + start, clock + end) for letter, start, end in timed]
                parts.append(samples)
                clock += len(samples) / RATE
        except Exception as e:  # noqa: BLE001 (any failure inside the model is a provider failure)
            raise ProviderError(f"indic-tiny could not speak this line: {str(e)[:160]}")
        audio = np.concatenate(parts)
        if not np.isfinite(audio).all() or np.abs(audio).max() < 0.01:
            raise ProviderError("indic-tiny returned no usable speech for this line.", "Check the words it was asked to say.")
        audio = audio / max(1.0, float(np.abs(audio).max()))        # loud vowels can pass full scale: turn down, never clip
        data = pcm_to_wav((audio * 32767.0).astype("<i2").tobytes(), RATE)
        check_wav(data)
        marks = lipsync.sounds_from_letters(letters)
        # A film cuts the silence before a take (all but 0.03 s of it) and sets the mouth's clock by the first mark, so
        # that mark is where the take is first heard: a "p" can begin with a tenth of a second of closed lips.
        window = RATE // 50         # FFmpeg listens to 20 ms at a time
        level = np.convolve(audio ** 2, np.ones(window) / window)[:len(audio)]
        heard = round(max(0.03, float(np.argmax(level > AUDIBLE ** 2)) / RATE), 3)
        marks = [[sound, max(start, heard), max(end, heard)] for sound, start, end in marks]
        marks[0][1] = heard
        return Audio(data, marks=marks)
