"""MeloTTS English, including Indian English, through sherpa-onnx on the CPU.

Only the five stock speakers in one local export. No account, downloads, reference audio
or project-supplied model paths. Planning and replaying a cached line need no runtime.
"""

from __future__ import annotations

import hashlib
import os
import re
from functools import lru_cache
from pathlib import Path

from ..errors import ProviderError
from .base import Audio, PreparedRequest, Provider, check_wav, pcm_to_wav
from .common import spoken_text

# https://huggingface.co/csukuangfj/vits-melo-tts-en (LFS SHA-256 and the two Git blob IDs).
MODEL = "vits-melo-tts-en"
REVISION = "9969cf40233d9ee504a6e1cde8aee9bab3ecf985"
FILES = {
    "model.onnx": (170_604_201, "5f72fbbc4105b008de8141049c0535b7a99a527ddb80fcbc0c0ac8a046997544"),
    "lexicon.txt": (4_814_824, "e62c733f4ee89c5ee9f6fd6d08eda80d3d96c3ad"),
    "tokens.txt": (1_440, "5ec7b51808821ae785a146b086be536b4f84e1e3"),
}
# The spellings (including EN-BR for British English) are from myshell-ai/MeloTTS-English.
SPEAKERS = {"EN-US": 0, "EN-BR": 1, "EN_INDIA": 2, "EN-AU": 3, "EN-Default": 4}
DEFAULTS = {"en-IN": "EN_INDIA", "en-US": "EN-US", "en-GB": "EN-BR", "en-AU": "EN-AU", "en": "EN-Default"}
SETUP = "See docs/VOICE_PROVIDERS.md#melotts for the sherpa-onnx package and the three local English files."


def model_dir() -> Path:
    folder = os.environ.get("SASTUDIO_MELOTTS_DIR")
    if not folder:
        return Path.home() / ".cache" / "sastudio" / MODEL
    try:
        path = Path(folder).expanduser()
    except RuntimeError:
        raise ProviderError("Could not find the home folder named in SASTUDIO_MELOTTS_DIR.", SETUP)
    if not path.is_absolute():
        raise ProviderError("SASTUDIO_MELOTTS_DIR must be an absolute path.", SETUP)
    return path


def verify_model(folder: Path) -> None:
    """Check all three files before the native runtime opens any of them."""
    for name, (size, expected) in FILES.items():
        path = folder / name
        try:
            if not path.is_file() or path.stat().st_size != size:
                raise ProviderError(f"MeloTTS needs {path} ({size:,} bytes).", SETUP)
            if name == "model.onnx":
                digest = hashlib.sha256()
            else:
                # Git identifies a text file by the hash of its blob header and exact bytes.
                digest = hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
            with path.open("rb") as stream:
                while block := stream.read(1 << 20):
                    digest.update(block)
            if digest.hexdigest() != expected:
                raise ProviderError(f"{path} does not match the expected MeloTTS English file.", SETUP)
        except OSError as e:
            raise ProviderError(f"Could not read {path}: {e.strerror}.", SETUP)


@lru_cache(maxsize=1)
def _load(folder: Path):
    try:
        import sherpa_onnx
    except (ImportError, OSError):
        raise ProviderError("MeloTTS needs the optional sherpa-onnx package.", SETUP)
    verify_model(folder)
    vits = sherpa_onnx.OfflineTtsVitsModelConfig(
        model=str(folder / "model.onnx"), lexicon=str(folder / "lexicon.txt"), tokens=str(folder / "tokens.txt")
    )
    model = sherpa_onnx.OfflineTtsModelConfig(vits=vits, provider="cpu", num_threads=2)
    config = sherpa_onnx.OfflineTtsConfig(model=model)
    if not config.validate():
        raise ProviderError("sherpa-onnx could not use the MeloTTS English files.", SETUP)
    engine = sherpa_onnx.OfflineTts(config)
    # The runtime can silently substitute speaker 0 for a missing speaker.
    if engine.num_speakers != len(SPEAKERS):
        raise ProviderError("MeloTTS needs the five-speaker English model.", SETUP)
    return engine


class MeloTTSProvider(Provider):
    name = "melotts"
    billable = False

    def validate(self, spec, lang):
        out = []
        if lang not in DEFAULTS:
            out.append((f"MeloTTS English cannot voice {lang}.", f"Use {', '.join(DEFAULTS)} or another provider."))
        if spec.model not in (None, MODEL) or spec.voice_id is not None:
            out.append((f"MeloTTS uses {MODEL} only.", "Remove model and voice_id. Choose a speaker by name."))
        if spec.speaker is not None and spec.speaker not in SPEAKERS:
            out.append((f"Unknown MeloTTS speaker '{spec.speaker}'.", f"Choose one of {', '.join(SPEAKERS)}."))
        for key, value in spec.settings.items():
            if key != "speed":
                out.append((f"Unknown MeloTTS setting '{key}'.", "The only setting is speed."))
            elif isinstance(value, bool) or not isinstance(value, (float, int)) or not 0.5 <= value <= 2.0:
                out.append(("MeloTTS speed must be a number from 0.5 to 2.0.", None))
        return out

    def prepare(self, utt, spec, rules):
        # A whole-cast override can choose this provider after the project was validated.
        issues = self.validate(spec, utt.language)
        if issues:
            raise ProviderError(*issues[0])
        text = utt.override or spoken_text(utt.resolved, self.name, rules)
        # This export looks up English words. Unrecognised symbols, including digits, can
        # disappear from an otherwise good take. Ask for the spoken form before generating.
        if not re.search("[a-zA-Z]", text) or re.search(r"""[^a-zA-Z\s.,!?:;'"‘’“”()…–-]""", text):
            raise ProviderError(f"MeloTTS needs English words for line {utt.line_id} [{utt.language}].",
                                f"Write numbers, symbols and other scripts in words under spoken.{utt.language}.")
        speaker = spec.speaker or DEFAULTS[utt.language]
        fields = {"model": MODEL, "revision": REVISION, "language": utt.language,
                  "speaker": speaker, "sid": SPEAKERS[speaker], "speed": float(spec.settings.get("speed", 1.0))}
        return PreparedRequest(self.name, text, fields, characters=0)

    def synthesize(self, req: PreparedRequest, *, key, transport, timeout) -> Audio:
        import numpy as np

        try:
            engine = _load(model_dir())
            text = req.text.lower().replace("’", "'")
            result = engine.generate(text, sid=req.fields["sid"], speed=req.fields["speed"])
            samples = np.asarray(result.samples, dtype=np.float32)
            rate = result.sample_rate
        except ProviderError:
            raise
        except Exception as e:
            raise ProviderError(f"MeloTTS could not speak this line ({type(e).__name__}).", SETUP)
        if rate != 44100 or samples.ndim != 1 or not np.isfinite(samples).all():
            raise ProviderError("MeloTTS did not return usable mono speech at 44,100 Hz.", SETUP)
        pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
        if not pcm.any():
            raise ProviderError("MeloTTS returned silence.", "Check the spoken words for this line.")
        data = pcm_to_wav(pcm.tobytes(), rate)
        check_wav(data)
        return Audio(data)  # No phoneme times in this export. Use the words and loudness.
