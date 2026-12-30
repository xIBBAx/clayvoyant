# A free voice that speaks Indian English

What was compared for [issue #22](https://github.com/xIBBAx/clayvoyant/issues/22), what was chosen, and what was
measured. To use the voice, see [Indic Tiny](VOICE_PROVIDERS.md#indic-tiny).

The issue asks for a voice that runs on an ordinary computer, needs no account and no key, speaks English with an Indian
accent, and may be downloaded by an MIT-licensed project. It should not be a cloud service, a cloned voice, or a model
whose licence forbids commercial use or redistribution. Knowing when each sound is said is a help, because it drives lip
sync.

**[Indic Tiny TTS: Indian English](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english) was chosen.** It is the only
candidate found with a woman's and a man's Indian voice, weights that allow commercial use, no account, and a time for
every letter. It also runs on ONNX Runtime, which the Kokoro voice already installs.

## What was measured

On 2026-12-30, on the reference laptop (Intel Core i7-10750H, under WSL2), with the real model:

| Check | Result |
|---|---|
| Speed: the 14 English lines of Nineteen Thirty in each voice, 183 s of speech | 7.9 s on the two threads it uses, 23 times faster than real time; 12.6 s on one, 14 times. Loading takes about 1 s |
| Memory | 260 MB at most |
| Words: all 188 different English lines of the examples and templates in both voices, 34 minutes of speech, transcribed by a speech recogniser that was not shown the text | 1.9% of the letters misheard; 73% of the takes heard exactly |
| Mouths: the moments the lips close (m, b, p) in the 28 takes of Nineteen Thirty, against [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync) listening to the sound | 86% within two frames of film, 5% more than a fifth of a second out. From the spelling and the loudness, as for a voice that gives no times: 42% and 32% |
| `sastudio voices install indic-tiny` | 91 MB in 47 s. Run again, it downloads nothing. A file with one changed byte is refused |

The recogniser was OpenAI's Whisper (`small.en`). It cannot judge an accent, and it stumbles over Hindi words and names
("Sanchar Saathi"). What it does show is that the first sound of a short sentence is sometimes unclear: "Who's Sam?" was
heard as "Khulsam" in one voice. "Who is Sam?" was heard correctly every time.

**Not measured:** how natural the accent sounds to people in India, and how the voice carries a whole film. That needs
listeners. Please [tell us](https://github.com/xIBBAx/clayvoyant/discussions) what you hear.

## What was compared

Checked on 2026-12-30 against each model's own page.

| Model | Indian-English voices | Size, and what it needs | Times for lip sync | Licence | Why not |
|---|---|---|---|---|---|
| **[Indic Tiny](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english)** | one woman, one man | 91 MB, ONNX Runtime | every letter | weights CC BY 4.0, code MIT | chosen |
| [MeloTTS English](https://huggingface.co/myshell-ai/MeloTTS-English) | one woman | 175 MB, [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | none | MIT; runtime Apache-2.0 | see below |
| [Pocket TTS, Indian English](https://huggingface.co/prasadvittaldev/pocket-tts-indian-english-male-indictts) | one man | 90 to 438 MB, PyTorch | none documented | MIT | one voice, and PyTorch |
| [Mithi v1 Edge](https://huggingface.co/Oomni/mithi-v1-edge) | ten voices for eleven languages, English among them | PyTorch, spaCy, eSpeak NG | none documented | Apache-2.0; eSpeak NG is GPL | many parts to install, some GPL |
| [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts) | several, chosen by a description | 3.75 GB, PyTorch | none documented | Apache-2.0 | large, and its files need an account |
| Piper, [NavGurukul's Indian voices](https://huggingface.co/navgurukul-ai-labs/text-to-speech-en-IN-piper) | one each | 64 MB, eSpeak NG | on some models | AGPL-3.0, GPL-2.0 | licence, and almost no description |
| [MMS English](https://huggingface.co/facebook/mms-tts-eng) and its Indian versions | one each | 145 MB, PyTorch | none | CC BY-NC 4.0 | no commercial use |
| [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), [Piper](https://github.com/OHF-Voice/piper1-gpl)'s own voices, [eSpeak NG](https://github.com/espeak-ng/espeak-ng), [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) | none listed | | | | no Indian English |

**MeloTTS** was tried first, on paper. Three things ruled it out, all found by reading its runtime. sherpa-onnx 2.0.4 gives
this model the wrong sound for every V ("have", "never", "of":
[k2-fsa/sherpa-onnx#2960](https://github.com/k2-fsa/sherpa-onnx/issues/2960)), and 170 of the 354 English lines in the examples and
templates have one. A word missing from its 1998 dictionary is spelled out letter by letter: "phishing", "WhatsApp",
"ransomware", "Aarav". And it cannot say when a sound is made.

In the [author's own test](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english#other-open-indian-english-models-same-test) on
100 news sentences, a recogniser misheard 1.1% of Indic Tiny's letters, 3.1% of MeloTTS's Indian voice and 0.5% of
Kokoro's American ones.

## What to keep in mind

- **It is new, and one person's work** (first published in November 2026). Clayvoyant downloads one fixed release and
  checks it, so a later change cannot alter your films. If the page goes away, the model already on your computer keeps
  working.
- **Its two speakers were recorded for the LIMMITS 2024 / SYSPIN corpus** of the Indian Institute of Science, published
  under CC BY 4.0. The model's author notes that the source does not document their consent to a voice model.
- **For the other Indian languages**, the same author publishes
  [eleven sister models](https://huggingface.co/collections/sulabhkatiyar/indic-tiny-tts-models-6aeae36f954418631a68676d). They
  would need text rules for each script, a listener for each language, and their licences read one by one.
