# Which voices should Clayvoyant use?

**Keep the speech models separate.** Clayvoyant already knows who speaks, which words
to say, when to reuse a take and how to move a mouth. Integrate existing voices there.
For [issue #22](https://github.com/xIBBAx/clayvoyant/issues/22), try the stock Indian-English
speaker in [MeloTTS English](VOICE_PROVIDERS.md#melotts). Keep the current cast until
listeners have checked the voice in a scene. One speaker cannot play an entire family
convincingly.

## Where the accent comes from

At [the base revision](https://github.com/xIBBAx/clayvoyant/tree/d15169845ee130c3b12ab196548b7b8201ac25a2),
`en-IN` selected British English in [Kokoro](../src/sastudio/voices/kokoro.py) by default
and American English in the [eSpeak preview](../src/sastudio/voices/offline.py).
A language tag describes the script's language. It cannot give a model a new accent.

[Characters](../src/sastudio/project.py) can choose a provider per spoken language.
`hi-Latn` changes the written Hindi and shares `hi-IN` audio. The [voice engine](../src/sastudio/voices/engine.py)
resolves spoken forms, hashes the request, reuses matching WAVs and records each generation.
Paid services need explicit approval and a budget. [Recorded lines](VOICE_PROVIDERS.md#recorded)
work in any language with permission from the speakers. They need a take for each line.

After [audio preparation](../src/sastudio/build.py), a take's duration determines the scene
timing. A provider can also give phoneme start and end times. Without them,
[lip sync](../src/sastudio/lipsync.py) uses the spelling and loudness. A list of sounds,
a predicted sentence length or the time it took to run a model cannot replace those marks.

## Evidence for the choice

Checked 29 December 2026. Sizes are approximate file sizes unless stated otherwise. Speed
figures come from different machines and tests. Only the Kokoro measurement is from a
Clayvoyant film.

| Option | Coverage and quality | Size and CPU | Phoneme times | Code and weights |
|---|---|---|---|---|
| **MeloTTS English** | [Five stock speakers](https://huggingface.co/myshell-ai/MeloTTS-English/blob/main/config.json), one labelled `EN_INDIA`. This is the English-only export. | [175 MB](https://huggingface.co/csukuangfj/vits-melo-tts-en/tree/9969cf40233d9ee504a6e1cde8aee9bab3ecf985) including dictionary. [Upstream reports real-time CPU](https://github.com/myshell-ai/MeloTTS/blob/main/docs/install.md#english-with-multiple-accents). This export still needs a local measurement. | [Waveform only](https://github.com/k2-fsa/sherpa-onnx/blob/v2.0.4/scripts/melo-tts/export-onnx-en.py). | [Original code](https://github.com/myshell-ai/MeloTTS/blob/main/LICENSE), [weights](https://huggingface.co/myshell-ai/MeloTTS-English) and [export](https://huggingface.co/csukuangfj/vits-melo-tts-en/blob/main/LICENSE) MIT. [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/blob/v2.0.4/LICENSE) Apache-2.0. |
| **Kokoro** | Clayvoyant offers US and British English and Hindi. The [upstream catalogue](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) spans eight languages, with uneven grades and pronunciation support. | 354 MB. [26 seconds for 47 seconds of speech](../README.md#what-it-costs-to-run) on an i7-10750H, [about 600 MB RAM](VOICE_PROVIDERS.md#kokoro). | [Yes with duration output](https://github.com/thewh1teagle/kokoro-onnx/blob/main/src/kokoro_onnx/__init__.py), as in the pinned model. | [Runtime MIT](https://github.com/thewh1teagle/kokoro-onnx/blob/main/LICENSE), [weights Apache-2.0](https://huggingface.co/hexgrad/Kokoro-82M). [Phonemizer](https://pypi.org/project/phonemizer/) and [eSpeak NG](https://github.com/espeak-ng/espeak-ng#license-information) GPL-3.0-or-later. Check individual voice credits. |
| **Piper** | [69 locales across 64 language codes](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md), including Hindi and regional Indian languages. English lists GB and US. Quality depends on the voice. | [One medium voice is 63 MB](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium). [Home Assistant reports](https://www.home-assistant.io/voice_control/voice_remote_local_assistant/) 1.6 seconds of speech per second on a Raspberry Pi with medium models. | [Experimental sample counts](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/ALIGNMENTS.md) on compatible or patched models. | [Current runtime GPL-3.0](https://github.com/OHF-Voice/piper1-gpl). Check each voice separately. The [Priyamvada Hindi card](https://huggingface.co/rhasspy/piper-voices/blob/main/hi/hi_IN/priyamvada/medium/MODEL_CARD) lists noncommercial training data. A catalogue label alone cannot clear that voice. |
| **eSpeak NG** | [136 languages and accents in development](https://github.com/espeak-ng/espeak-ng/blob/master/docs/languages.md). Robotic but useful for previews. No listed Indian-English accent. | [A few MB](https://github.com/espeak-ng/espeak-ng), formant synthesis on CPU. | Clayvoyant's command reads WAV only. | GPL-3.0-or-later. No neural weights for the built-in formant voices. |
| **[Supertonic 3](https://huggingface.co/Supertone/supertonic-3)** | One model for 31 languages, including Hindi and English. The authors report fewer repeated and skipped words than version 2. No specific Indian-English selection documented. | [398 MB of ONNX files](https://huggingface.co/Supertone/supertonic-3/tree/main/onnx). Runs on CPU. | Public example returns a waveform and total duration only. | Sample code MIT. [OpenRAIL-M weights](https://huggingface.co/Supertone/supertonic-3/blob/main/LICENSE) carry use restrictions that must be passed on. |
| **[Indic Tiny TTS English](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english)** | Two Indian-English voices, calm delivery. The card flags occasional lost first words and undocumented speaker consent for model release. Defer. | 90 MB per format. Author reports 7 times real time on one x86 thread. | Character input, no documented timed phoneme output. | Runtime and vocoder MIT, acoustic weights CC BY 4.0 with attribution. Optional romanisation data has separate terms. |
| **[Mithi v1 Edge](https://huggingface.co/Oomni/mithi-v1-edge)** | Ten voices across English and ten Indian languages. Flatter expression, no published listening study or distinct `en-IN` selection documented. | 46 MB including tokenizer, plus PyTorch and language dependencies. CPU supported, throughput unverified. | Public example returns audio only. | Model and code Apache-2.0. Check the separate text tools, including eSpeak NG. |
| **[Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts)** | Indian English and 20 other languages. The card lists 69 voices across them and supports prompts for delivery. | [3.75 GB weights](https://huggingface.co/ai4bharat/indic-parler-tts/tree/main). CPU example, no comparable laptop timing. | Example returns audio only. | [Parler code](https://github.com/huggingface/parler-tts/blob/main/LICENSE) and this checkpoint Apache-2.0. |
| **[Meta MMS](https://arxiv.org/abs/2305.13516)** | 1,107 languages with separate models. A language count says little about acting or accents. | [36.3M parameters for English](https://huggingface.co/facebook/mms-tts-eng). CPU inference possible, throughput unverified. | Standard output lacks labelled phoneme spans. | [Transformers VITS code](https://github.com/huggingface/transformers/blob/main/src/transformers/models/vits/modeling_vits.py) Apache-2.0. English weights CC BY-NC 4.0, excluded by #22. |

In the [Indic Tiny author's comparison](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english#other-open-indian-english-models-same-test)
on 100 FLORES-200 news sentences, Whisper's character error rate was 3.07% for MeloTTS
`EN_INDIA`, 1.08% for Indic Tiny, 1.06% for Indic Parler and 0.46% for US Kokoro. This
measures recognition on that text. It cannot tell us whether the accent fits the scene.
The comparison names the upstream model. The
[ONNX conversion](https://github.com/k2-fsa/sherpa-onnx/blob/v2.0.4/scripts/melo-tts/export-onnx-en.py)
uses a dictionary and zeroed BERT inputs, so its scores may differ.

**Why start with MeloTTS?** The English export has an explicit Indian speaker, permissive
weight terms and a CPU runtime that works with three local files. The
[native Python route](https://github.com/myshell-ai/MeloTTS/blob/main/melo/download_utils.py)
can fetch checkpoints. Indic Parler merits a trial for a larger cast if a machine can
handle its size and speed. The speaker label and MIT licence alone do not establish
consent for every recording used to train MeloTTS. Check provenance before distribution.

**Training our own** would still need rights-cleared performances, pronunciation data,
training, timing output, CPU optimisation and listening tests for each new language.
For scale, the Indic Tiny card reports about 40 hours of recordings and 8.6 hours on
two T4 GPUs for one two-speaker acoustic model with an existing vocoder. Costs vary with
the languages, data and training approach. Revisit training for a specific gap after
testing licensed alternatives and securing appropriate rights.

## Before changing a template

At the base revision, the four examples and four freshly initialised templates contained
354 English lines. Planning them with `--voices melotts` on this branch selected `EN_INDIA`
for all 331 `en-IN` lines and `EN-BR` for the other 23 `en-GB` lines. All 476 default
requests across languages retained their text, provider, character count and cache key.
These checks cover preparation. Listening still requires a real model.

1. Use the [local setup](VOICE_PROVIDERS.md#melotts). On the same laptop, time the 14
   English lines in `examples/nineteen-thirty` separately for each provider, in fresh
   project copies. Use `voices generate --lang en-IN --voices melotts` and then the
   equivalent with `kokoro`. Record CPU, threads, package versions, peak memory, first
   line latency and elapsed seconds divided by generated audio seconds. Time cache hits
   separately. A ratio below 1 means generation beat real time.
2. Ask Indian-English listeners to transcribe names, initials and numbers without
   subtitles, then judge accent, expression and distinctness in the scene. Check every
   dropped word. Try the 46 English lines in the India template next. Keep Hindi and
   `hi-Latn` on their shared takes. Check pauses and mouth closures against the audio.
3. Keep the adapter opt-in until those checks pass. The current tests simulate the
   runtime and use real WAV preparation and a cards render. They establish no listening
   result. Before bundling files, review [notices and dictionary provenance](ASSET_LICENSES.md#tools-you-install-yourself-not-included)
   and the rights to the recorded material separately.

For wider coverage, test Spanish, Italian and Brazilian Portuguese first with the
existing Kokoro files and text processing. Each has multiple upstream voices and uses
Latin letters, which the mouth and subtitle code already handles. The current
[fallback](../src/sastudio/lipsync.py) also recognises Devanagari and eight related scripts.
For languages missing from Kokoro, evaluate Piper voices one at a time. Pair each spoken
language with tested text handling, fonts, subtitles, pronunciation and a timing check.
Keep recordings available wherever there is no suitable model. Never silently substitute
English for an unsupported language.
