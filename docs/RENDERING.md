# Rendering

`sastudio render` turns a project into a finished film: a video, subtitles in two formats, a
transcript and a manifest. The cards renderer needs Python and FFmpeg, no GPU and no Blender.
Clay films also need Blender and the sculpting extra (see [Clay films](#clay-films)). Neither
renderer needs an account when you use free voices.

```bash
sastudio render my-film                                  # the whole film, with the project's settings
sastudio render my-film --renderer cards                  # cards, even for a project set to clay
sastudio film my-film --preset draft                     # film in clay, in Blender
sastudio render my-film --preset draft                   # fast, small, for checking timing
sastudio render my-film --scenes too_good_email          # one scene (or a comma-separated list)
sastudio render my-film --lang hi-IN                     # one of project.languages
sastudio render my-film --voice-fallback offline         # placeholder voices for lines not generated yet
```

## Renderers

| Renderer | How to choose it | What it draws |
|---|---|---|
| `cards` (the default) | `sastudio render`, or `--renderer cards` | A clean 2D layout: your logo and colours, scene titles and headlines, each character's portrait with a name label, the speaker highlighted, subtitles, key-point cards, an intro card and a closing card with your reporting address. |
| `clay` | `sastudio film`, or `--renderer clay` | Sculpted clay characters filmed in Blender on twos: sets, cameras, light, acting, lip sync. Needs Blender 4.2 or newer and the `clay` extra. See [CLAY_MOTION.md](CLAY_MOTION.md). |

Set a project's renderer in `studio.yaml` (`render.renderer: cards` or `clay`). `sastudio render`
uses that setting (cards if none is given); `--renderer` overrides it for this render, and
`sastudio film` chooses clay.

The five character portraits that ship with the starter project are images, so the cards
renderer uses them on any computer. The clay engine that made them, Sultan, now ships with the
package. With the clay requirements installed, `sastudio clay build my-film` sculpts the cast;
`sastudio clay portraits my-film` renders stills in `assets/characters/<id>_clay.png` (add `--force`
to replace existing stills). Point `look.portrait` at the still you want to use, or any PNG with a
transparent background
([CHARACTERS.md](CHARACTERS.md)).

## Presets

Every preset is 24 frames per second, H.264 video (`yuv420p`, BT.709) with AAC stereo audio at
48 kHz.

| Preset | Size | Encoder setting | Use it for |
|---|---|---|---|
| `draft` | 960 x 540 | CRF 30, `veryfast` | checking timing and wording while you edit |
| `preview` | 1280 x 720 | CRF 23, `fast` | sharing a review copy |
| `final` | 1920 x 1080 | CRF 16, `slow` | the film you publish |

Set the default in `studio.yaml` (`render.preset`) and override it with `--preset`. The `final`
preset has not yet been run for a whole clay film; the sample was filmed at `preview`.

### Character styles

In a cards film, `render.character_style` picks how characters look: `v1` sketch, `v2` flat, `v3`
cutout or `v4` clay portraits (the default); `look.style` overrides it for one person. A `v4`
portrait is a still, not a film in Blender. With `v4`, a character described in `look.design`
without a portrait falls back to `v2` flat. The drawn styles (v1-v3) animate the speaker's mouth and blinks
on twos; see [CHARACTERS.md](CHARACTERS.md#four-styles). Changing the style re-renders every scene
once; the figures are drawn once per design and kept in `.studio/work/figures`.

Measured on the machine in [REQUIREMENTS.md](REQUIREMENTS.md): drawing all six variants
of one character takes about 0.3 s (flat), 0.4 s (sketch) and 0.9 s (cut-out); a 75-second scene at
1280x720 renders in 14-20 s from a clean cache in a drawn style, against a few seconds with the `v4`
clay portraits, because a drawn speaker's face changes 12 times a second while a portrait is one
still picture. That is the cards renderer only. Filming in clay with Blender (`sastudio film`, below)
is a different job and much slower: seconds per drawing, about an hour for the 82-second sample film
on a laptop GPU.

### A final film needs your real reporting address

Every template ships the placeholder `security@example.com` and `https://example.com/report`, which
use domains reserved for examples (RFC 2606 and RFC 6761): nobody receives mail or reports there.
A film cannot be corrected once it is shared, so `--preset final` refuses to render while the
reporting email or URL (including any per-language `translations`) uses such a domain. `validate`
points them out as notes, and draft and preview renders list them in the manifest's warnings.
For a demonstration film, add `--allow-placeholder-contacts`.

## What a render produces

For a project titled "Security Awareness in Twelve Stories" built in `en-IN`, the output
folder (`render.output`, default `build/`) contains:

```
build/en-IN/
  Security_Awareness_in_Twelve_Stories.en-IN.mp4
  Security_Awareness_in_Twelve_Stories.en-IN.srt          subtitles (SubRip)
  Security_Awareness_in_Twelve_Stories.en-IN.vtt          subtitles (WebVTT)
  Security_Awareness_in_Twelve_Stories.en-IN.transcript.txt
  manifest.json
```

Rendering only some scenes adds their ids to the name
(`..._too_good_email.en-IN.mp4`) and leaves out the intro and closing cards, so a scene can be used
on its own.

`manifest.json` records the tool version, preset, every scene's frame count and length, which
scenes were rendered or reused, which lines used placeholder voices, the measured loudness, what
`ffprobe` found in the finished file, and a SHA-256 checksum of every output. It contains file
names, not folder paths.

After encoding, the build checks the film with `ffprobe`: the number of video frames must equal
the timeline, and the audio must last as long as the video. If either check fails, the build stops
with an error instead of leaving a broken file.

### For phones and walls

Three more commands make other shapes of the same project, reusing everything already built:

```
sastudio share my-film                # build/<lang>/<film>.<lang>.phone.mp4, and build/clean/<lang>/
sastudio posters my-film              # build/<lang>/posters/: one PNG per scene and posters.<lang>.pdf
sastudio lesson my-film               # build/<lang>/<film>.<lang>.lesson.html, beside the film
```

`share` builds the film once more without subtitles in the picture (into `build/clean/<lang>/`,
with its `.srt`, for players that show their own captions), then lays it out at 720x1280 for a
phone held upright: the organisation and the title at the top, the film across the middle, each
line's words below it in large type set in the font its script needs, and where to report along
the foot. The encode is sized to stay under `--max-mb` (15 MB by default). `posters` prints each
scene's headline and key point as an A4 or Letter page at 300 dpi. `share --each` makes one phone clip
per scene, and `share --scenes a,b` only the scenes named. `share` uses the project's
`render.renderer`: set it to `clay` for clay phone clips.

`lesson` writes the script as one web page per language, for anyone a film does not suit: a screen
reader, text at twice the size, a slow connection, a printed handout. Every line is there with its
speaker, each scene's key point, the people with portraits and where to report. The page needs
nothing else (no scripts, no fonts or pictures from elsewhere, no tracking), reflows at 200% zoom,
keeps 4.5:1 contrast, moves scene by scene from its contents with the keyboard and prints a scene a
page. The starter's English page is about 40 KB. `lesson --out folder` puts every language in one
folder to send or put on an intranet as it is.

## Only what changed is rendered again

Each scene video is stored in `.studio/work/<language>/scenes/` with a key made from everything
that affects its pictures: the scene's timeline (text, timing, speakers), the look (logo, colours,
portraits, backdrop images, subtitle settings), the preset and the tool version. If the key
matches and `ffprobe` still counts the expected number of video packets, the scene is reused;
if that check fails, it is rendered again. Changing a logo re-renders every scene but re-voices
nothing. In a cards film, changing just one line usually re-renders its scene.

Clay films also cache each filmed shot by its own inputs, rigs and engine code. Unchanged shots
are reused even when the scene videos need to be assembled again.

Voices have their own cache (see [VOICE_PROVIDERS.md](VOICE_PROVIDERS.md#cache)).
`sastudio clean my-film` deletes the scene videos and work files in `.studio/work/`. It keeps the
finished films in the output folder, sculpts, filmed shots and the voice cache, which may have
cost money. Delete the output folder yourself if you want it gone.

## Sound

- Each spoken line is converted to mono 48 kHz, trimmed, and levelled to about -18 LUFS with
  peaks at or below -2 dBFS, so voices from different providers sit at the same level.
- The mix (dialogue, the sounds of what happens, the air of each place, music) is mastered to
  -16 LUFS integrated with a -1.5 dBTP true-peak ceiling: one gain to the loudness, then a
  look-ahead true-peak limiter. The encoded film is measured again by FFmpeg's EBU R 128 meter,
  and mastered again if the codec pushed a peak over the ceiling; the manifest records what the
  film itself measures, and the build warns when a target is not met.
- Films made with silent placeholder voices have no dialogue to measure against: their sound is
  levelled to a nominal dialogue level, and a film with no sound at all is reported as silent.
- Optional background music: `render.music: assets/music.mp3` (matched in loudness to the voices;
  `render.music_volume_db` moves it from there, -24 being the default), or several tracks per
  scene with `sound.music`. The project ships no music; use only music you are licensed to use.
- Everything about sound, from footsteps to mastering: [SOUND.md](SOUND.md).

## Subtitles

- `.srt` and `.vtt` files are always written, with cue times taken from the real audio of each line.
- Lines are wrapped to at most 42 characters and 2 lines per cue. Long lines become several cues.
- `render.burn_subtitles: true` also draws them into the picture (the starter templates do this).
  With `false` the film has no text over the action and players show the subtitle file instead.
- `render.subtitle_speaker_labels: true` puts the speaker's name before each cue in the `.srt`
  file ("MIRA: ..."). The `.vtt` file always names the speaker with WebVTT voice tags
  (`<v Mira>`), which players can show or hide. Burned-in subtitles never carry a label; the
  picture already shows who is speaking.
- The build warns when a cue is faster than 20 characters per second, wider than 42 characters,
  or overlaps the next one.

## Intro, closing card and backdrops

- `render.intro` (default on): title, subtitle, organisation name and `organization.announcement`.
- `render.outro` (default on): "Seen something suspicious? Report it to" with
  `organization.security_email`, `organization.reporting_url` and the optional credits from
  `project.credits`. The words the renderer adds itself ("Key point", the closing prompt, the topic
  on each scene's title card) have built-in English and Hindi versions and can be changed per
  language in `project.labels` ([CONFIGURATION.md](CONFIGURATION.md#project)).
- `setting.image` on a scene sets a backdrop picture (PNG, JPG or WebP inside the project). Without
  it, scenes use the organisation's background colour. `setting.backdrop` and
  `setting.time_of_day` are descriptive only; the cards renderer does not draw them.

## Speed and memory

Cards scenes and the assembly of clay scenes run in parallel. `--jobs` sets how many at once
(default: half your CPU threads, at most 6), and each scene's encoder gets an equal share of the
threads. Clay shots are filmed one Blender at a time. Memory, not CPU, is usually the limit:
lower `--jobs` if your computer starts swapping.

Measured on one machine (Intel Core i7-10750H, 12 threads, 7.7 GB available to WSL2, FFmpeg 6.1.1),
rendering the 12-scene starter film (14 min 19 s, silent placeholder voices), re-measured on
2026-11-11. Examples, not promises:

| Job | Wall clock | Peak memory |
|---|---|---|
| Whole starter film, `preview` (1280 x 720), `--jobs 4` | 90 s | 244 MB |
| Whole starter film, `final` (1920 x 1080), `--jobs 3` | 2 min 41 s | 621 MB |
| Re-running the same render with nothing changed | every scene reused | |
| Three-scene example, `draft`, English / Hindi (measured for 0.1.0, not re-run) | 14 s / 21 s | 126 MB / 128 MB |

The cards renderer draws with Pillow and encodes with FFmpeg's x264 on the CPU. A GPU does not
speed it up.

## Clay films

`sastudio film my-film` (the same as `sastudio render my-film --renderer clay`, or `sastudio render`
with `render.renderer: clay` in `studio.yaml`) films the scenes in Sultan and puts them through the
same assembly as every other film: subtitles, cards, intro and outro, loudness, the manifest.

Install Blender 4.2 or newer and the sculpting extra (see [INSTALLATION.md](INSTALLATION.md)).
For clay films with the free neural voice, from a checkout:

```bash
pip install -e ".[clay,voices]"
sastudio voices install kokoro           # once
sastudio film my-film --preset draft --voices kokoro
```

From PyPI, use `pip install "clayvoyant[clay,voices]"` instead. The `voices` extra and the Kokoro
download are only needed if you use Kokoro. A GPU makes filming quicker; it is not required.
Rendering on a remote GPU is not built.

| | |
|---|---|
| Presets | `draft` 960x540 at 6 samples, `preview` 1280x720 at 12, `final` 1920x1080 at 24 |
| Cadence | on twos: twelve drawings a second |
| Reuse | each shot is stored by a hash of what can affect it, including rigs and engine code; an interrupted shot resumes at its first missing drawing |
| Watchdog | Blender is stopped if it draws nothing new for 20 minutes (`SASTUDIO_CLAY_STALL_MINUTES`) and a recoverable failure starts the shot once more (`SASTUDIO_CLAY_RETRIES`, default 1); a drawing of one flat colour is thrown away and drawn again; no Blender outlives sastudio, even after `kill -9` on Linux |
| Disk | `sastudio clean <project> --shots` lists filmed shots nothing uses any more (a dry run until `--yes`) |
| Where | sculpts in `.studio/rig`, shots in `.studio/cache/clay`, voices in `.studio/cache/voices` |
| Device | `SASTUDIO_CLAY_DEVICE=CPU` skips the GPU request; by default a GPU is asked for and the CPU is the fallback, and the log says which was used |
| Blender | `SASTUDIO_BLENDER` names the program; on WSL2 a Windows `blender.exe` works and paths are converted |

A scene's title is laid over a filmed opening shot rather than a card; a name tag appears the first
time each person speaks. `sastudio check my-film` poses and measures every planned drawing without
drawing it. A shot that fails the physical checks is refused before filming. Imported models can
stand, walk, turn, look, talk and gesture; they do not sit or use hands. CI has no Blender, so the
clay smoke test only runs where Blender is installed. How it works and what it costs:
[CLAY_MOTION.md](CLAY_MOTION.md).

## Problems

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md#rendering).
