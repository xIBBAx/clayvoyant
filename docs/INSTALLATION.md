# Installation

You need **Python 3.11 or newer** and **FFmpeg**. Everything else is optional.

| You want to | Install |
|---|---|
| Make a film with the cards renderer (any computer) | Python, FFmpeg, this package |
| Make a film in clay stop motion | + Blender 4.2 or newer, the `clay` extra |
| Hear a free placeholder voice | + espeak-ng (optional; otherwise timed silence) |
| Hear free neural voices (Kokoro) | + the `voices` extra, the model (downloaded once) |
| Try Indian English offline (experimental) | + [MeloTTS English](VOICE_PROVIDERS.md#melotts), three local files and sherpa-onnx |
| Use your own recorded voices | WAV files for the lines |
| Use paid voices | A Sarvam or ElevenLabs account and key ([API_SETUP.md](API_SETUP.md)) |

No Docker, no Node.js and no cloud account are needed to make a film locally. The cards renderer
needs no Blender, including when it uses still clay portraits (`v4`). Clay films (`sastudio film`)
also need [Blender](https://www.blender.org/download/) 4.2 or newer on `PATH` (or named in
`SASTUDIO_BLENDER`) and the sculpting extra. Use Blender's official build, or one with Cycles
and OpenImageDenoise support: Sultan enables denoising, and some Linux distribution builds omit
it. A GPU makes clay films quicker and is not required ([CLAY_MOTION.md](CLAY_MOTION.md)).

## Try it in your browser

[Open the repository in GitHub Codespaces](https://codespaces.new/xIBBAx/clayvoyant). Its dev container
([.devcontainer/devcontainer.json](../.devcontainer/devcontainer.json)) brings Python 3.12, FFmpeg, espeak-ng,
this package with `.[voices]`, and the free Kokoro voice (downloaded once, about 354 MB). When the terminal opens:

```bash
sastudio init my-film --template india --style v3
sastudio render my-film --preset draft
```

The film is written to `my-film/build/en-IN/`; right-click it in the file list and choose Download.
The drawn styles (`v1` sketch, `v2` flat, `v3` cut-out) talk and blink; the `v4` cards style uses
still portraits where supplied. Both work without Blender. `sastudio film` needs Blender, which
this container leaves out (a much larger image). If the Kokoro download failed, run
`sastudio voices install kokoro` again, or render with `--voices offline` for placeholder voices.

Measured by the [Dev container workflow](../.github/workflows/devcontainer.yml), which builds this container the way
Codespaces does on every change to it (a 4-core GitHub-hosted runner, 23 November 2026):

| | |
|---|---|
| First start: image pull, FFmpeg, the package, the Kokoro voice | 49 seconds |
| The two commands above (india template, `v3`, `draft`) | 3 minutes 47 seconds for a 5 minute 10 second voiced film |
| Disk | 2.85 GB in all, 1.19 GB of it added on first start |

A smaller machine is slower to render; the first start is mostly downloads.

## 1. Python and FFmpeg

**Ubuntu / Debian / WSL2**

```bash
sudo apt update
sudo apt install python3 python3-venv ffmpeg git
```

**Windows 10/11** (PowerShell)

```powershell
winget install --id Python.Python.3.12 --exact
winget install --id Gyan.FFmpeg --exact
winget install --id Git.Git --exact
```

Open a new terminal afterwards so `python`, `ffmpeg` and `git` are on your PATH.

**macOS:** `brew install python ffmpeg git`. macOS has not been tested yet.

Check: `ffmpeg -version` should print a version line, and its configuration should include
`--enable-libx264`. `sastudio doctor` checks this for you.

## 2. This package

Install the published package in a virtual environment:

```bash
python3 -m venv .venv
. .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install clayvoyant
clayvoyant doctor
```

Or install from a checkout (which also gives you the example projects):

```bash
git clone https://github.com/xIBBAx/clayvoyant
cd clayvoyant
python3 -m venv .venv
. .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -e .
sastudio doctor
```

`sastudio doctor` lists what is installed and what is missing, with a fix for each problem.

With [uv](https://docs.astral.sh/uv/), `uv sync` installs the exact versions pinned in `uv.lock`,
and `uv run sastudio doctor` runs the tool.

For clay films, install `pip install "clayvoyant[clay]"` from PyPI or `pip install -e ".[clay]"`
from a checkout. Install Blender as well, then run `sastudio doctor`. Both `clayvoyant` and
`sastudio` are names for the same command.

## 3. Optional: free placeholder voice (espeak-ng)

- Ubuntu/WSL: `sudo apt install espeak-ng`
- Windows: install the `.msi` from the [espeak-ng releases page](https://github.com/espeak-ng/espeak-ng/releases)
  (not yet tested on Windows by the maintainer).

If espeak-ng is missing, offline voices are timed silence: the film still renders, with
subtitles, so you can check timing and layout.

If espeak-ng is installed somewhere unusual, set `SASTUDIO_ESPEAK` to the program's path.

## 4. Optional: free neural voices (Kokoro)

```bash
pip install "clayvoyant[voices]"     # from a checkout: pip install -e ".[voices]"
sastudio voices install kokoro      # downloads the model once (about 350 MB)
```

For both clay films and Kokoro, install `clayvoyant[clay,voices]` (or `.[clay,voices]` from a checkout).
Kokoro runs locally, with no API key. Give a character `voice: { provider: kokoro }` or add
`--voices kokoro` to a render; the India template already uses it. See [VOICE_PROVIDERS.md](VOICE_PROVIDERS.md#kokoro)
for languages, voices and their limits.

## Environment variables

| Variable | Purpose |
|---|---|
| `SARVAM_API_KEY`, `ELEVENLABS_API_KEY` | your provider keys (only for `--live` generation; see [API_SETUP.md](API_SETUP.md)) |
| `SASTUDIO_FFMPEG`, `SASTUDIO_FFPROBE` | FFmpeg programs, if not on PATH |
| `SASTUDIO_ESPEAK` | espeak-ng program, if not on PATH |
| `SASTUDIO_BLENDER` | Blender program, if not on PATH |
| `SASTUDIO_KOKORO_DIR` | directory for the local Kokoro model |
| `SASTUDIO_MELOTTS_DIR` | absolute directory containing the [MeloTTS English files](VOICE_PROVIDERS.md#melotts) |

## Where it has been tested

| Environment | What was run | Result |
|---|---|---|
| Ubuntu 24.04 under WSL2 on Windows, Python 3.13.13, FFmpeg 6.1.1 | full test suite; the 12-scene starter film in `preview` and `final`; the example project in English and Hindi | passed (November 2026) |
| Same machine, clean virtual environments, Python 3.11, 3.12 and 3.13, installed from the built wheel | `sastudio --version`, `doctor`, `init`, `validate`, `render` | passed (November 2026) |
| GitHub Actions ([ci.yml](../.github/workflows/ci.yml)): Ubuntu and Windows, Python 3.11, 3.12, 3.13 | lint, tests, package build, install from the wheel and a draft render, on every push and pull request | results on the repository's Actions tab |
| Windows 11, Python 3.13, native (no FFmpeg installed) | test suite; `init`, `validate`, `script` in Hindi, `doctor` | 148 passed, 11 skipped (FFmpeg-dependent and POSIX-only tests); commands work, including Hindi output (November 2026). A Windows render with FFmpeg is covered by CI only |
| macOS | | not tested yet; reports welcome |
