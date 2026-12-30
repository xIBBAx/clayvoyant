# Changelog

## Unreleased

- **Free Indian English, offline.** A new voice provider, `indic-tiny`, reads English in an Indian accent in a woman's and
  a man's voice, on an ordinary CPU, with no account and no key: `sastudio voices install indic-tiny` (91 MB, once), then
  `--voices indic-tiny`. It reports how long it holds each letter, so mouths in clay films follow it. The model is Indic
  Tiny TTS by Sulabh Katiyar (CC BY 4.0): films made with it carry the credit in their manifest. Existing projects keep
  their voices and their cached takes (#22).
- **`sastudio voices plan` and `voices generate` take `--voices`**, as `render` and `film` do, and the plan says which
  accent each language is read in (`en-IN read as en-GB`).
- **A whole-cast voice is refused in a language it cannot read.** `--voices kokoro` on a Spanish project read every line
  as British English without a word. It now stops before anything is made.

## 0.4.1 (2026-12-18)

A security release: a project from someone else could run commands on the computer that rendered it, and send writes
and deletes outside its folder. Update if you render projects you did not write yourself. With them, walks round
people, doors, the lesson page and the fixes since 0.4.0. Clay shots are filmed again after updating.

- **Walks that the lines leave no time for are said before filming.** `sastudio validate` times every walk on the set's
  own marks and the walker's own pace, and warns when the next direction for the same person comes before the walk can
  be over (sent to the far table and told to get up on the next line), in the words the film's log uses (#38).
- **A Blender that cannot film is named before any work.** `sastudio film`, `motion`, `check` and `clay portraits`
  ask Blender for its version, Cycles and the OpenImageDenoise denoiser first, and stop with the fix when it is older
  than 4.2 or a distribution build without the denoiser (every drawing used to fail, shot after shot, after the
  voices and characters were made). `sastudio doctor` reports the same, and finds `blender.exe` under WSL as filming
  does.
- **Security: a project can no longer choose the program that reads its lines.** `voices.providers.offline` took an
  undocumented `espeak_path`, and the free offline voice ran whatever program it named with the dialogue on its
  standard input, so a project from someone else could run commands when it was rendered. Where espeak-ng is now
  comes only from `SASTUDIO_ESPEAK` or `PATH`; the offline block accepts only `engine`, and an offline `voice` must
  be an espeak-ng voice name.
- **Every chair has room to be stood at.** A Blender test measures how far each chair at a seat mark of every set can
  be pushed back against what a person needs to stand in front of it. It found the classroom's three chairs short (43
  cm of 51): the teacher's desk now stands clear of the wall and the back row clear of the front row's chairs. A chair
  short of room is named in `sastudio film` and `sastudio check` with what stands behind it (#40).
- **Security: links in a project cannot send a write or a delete outside it.** A project from someone else could carry
  symbolic links in its own folders: `clean` then deleted the work folder of wherever `.studio` pointed, `clean
  --shots --yes` every folder in what `.studio/cache/clay` pointed to, the ledger was appended to a linked file, a film
  was written through a linked language folder, and `model import` overwrote the file a link named. Such a project is
  now refused as it loads, by name; `clean`, shot deletion and model import check again before they act; `posters`
  keeps `render.output` inside the project, as `render` already did.
- **A folder with an apostrophe in its name works.** Scenes were joined, the phone film laid out and silent previews
  encoded through FFmpeg lists that did not escape a quote in a path, so a project under `C:\Users\D'Souza` (or any
  folder like `Bob's films`) rendered every scene and then failed with `Impossible to open`.
- **A take made again reaches the film, and a take cut short is never used.** The cleaned copy of each voice take was
  named only by the take's cache key and reused whenever a file was there: a broken take deleted and generated again
  (as the troubleshooting guide says) kept its old copy in the film, and Ctrl+C while a take was cleaned left a copy
  cut short that every later build used. The copy is now named by what the take holds and moved into place only when
  it is finished. Scenes made with cards render once more after the update.
- **An over-the-shoulder is framed by the near head, not filled by it.** In Nineteen Thirty's two over-the-shoulders
  the listener's head, seen from behind, spanned 41% of the frame's width. The camera now measures it through the real
  lens and moves back, out to the side, or both, until it spans a third at most, only to places with nothing of the
  set in front of the lens or beside it; where none is far enough, the lens widens a little, never under 35 mm (#43).
- **Security: pictures are read as PNG, JPEG or WebP only.** Pillow guessed each file's format from its bytes, so a
  PostScript file named `logo.png` was handed to Ghostscript, an outside program. A picture over 40 megapixels is now
  refused before it is decoded (one just under 80 used to be decoded with only a warning), and the cached drawings a
  project folder holds are read as PNG only.
- **A voice run that ended without tidying up no longer blocks the project for six hours.** Its lock is taken over at
  once when the process that left it is gone from this computer (asked safely on Windows too), and a build whose
  voices are all made takes no lock at all.
- **A misspelt scene id is said plainly.** `--scenes nosuch` rendered nothing and ended in `Joining scenes failed:
  [concat] No files to concat`; `render`, `film`, `share`, `check`, `direct` and `validate` now refuse it before any
  work and list the scene ids (#66).
- **A failed scene keeps the others.** The first scene that failed to render raised before the stamps of the scenes
  rendered beside it were written, so they were rendered again next time. They are kept now, the scenes not yet
  started are not begun, and the failure is still raised (#65).
- **What programs say is read as UTF-8 on every system, and `doctor PROJECT` checks the project's voices.** Output
  from FFmpeg, ffprobe and the sculptor was decoded with the system code page (cp1252 on most Windows computers), so a
  Devanagari folder name could end the check of a stored scene in a traceback. `sastudio doctor PROJECT` now checks
  the free voices the characters use (kokoro-onnx and its model, espeak-ng when asked for), where it used to pass
  everything and leave the render to fail on its first line (#69).
- **A moved project reuses its scenes; a change in text shaping draws them again.** A scene video's key held each
  take's full path, so copying or moving a project rendered every scene again; it names each take by its file now,
  whose name holds a hash of what it says. Whether Pillow shapes text with Raqm (and its version and FreeType's) is
  part of the key, so titles drawn before Raqm was installed are not reused (#67).
- **Security: the smaller things a project from someone else could still reach.** A recording, a library sound or
  a clay portrait linked from outside the project is refused or passed over; a Kokoro model folder is checked by
  each file's SHA-256, not its size, before onnxruntime reads it; `check --filmed` uses the project's own rig and the
  package's font and refuses a job naming a model outside the project; your own `.env` comes before a project's; a
  `sound.library` entry is a pack only when it is a plain name; a file nested too deeply is a plain error; and a
  project's files together are capped at 16 MB (#68).
- **A lesson page for every language.** `sastudio lesson` writes the script as one self-contained web page per
  language: every line with its speaker, each key point, the people with portraits and alt text, and where to report.
  No scripts and nothing from elsewhere; it reflows at 200% zoom, keeps 4.5:1 contrast, moves scene by scene with the
  keyboard and prints as a handout. A new workflow opens it in Chromium and runs axe on it at WCAG 2.2 AA (#25).
- **`sastudio check --lang`.** The check timed every shot from the English words, so it said nothing about a film in
  another language, whose lines last as long as its own takes. `check --lang hi-IN` makes (or reuses) the free voices
  and times every shot exactly as `film --lang hi-IN` will, so a shot that would be refused shows up before filming,
  not hours into it; `--voices` gives the whole cast one free voice, as `film --voices` does. Nothing paid is called.
- **Walks go round people, and doors open and shut round whoever walks through them.** Walks were routed round the
  furniture only: in a scene written the way a new user would, Aarav walked in through Mira, 23 cm deep. People
  standing or seated are on the routing map now, and somebody who would cross another person's walk at the same moment
  waits a step (#37). Coming in through the office door he appeared inside the leaf's sweep while it was still opening
  and passed 2.5 cm into it: the door now opens before anyone is in its sweep, shuts once they are out of it, and walks
  go round it while it stands open (#44). Every drawing of the staging project, Held Door, Nineteen Thirty and The
  Fast One is still clean.
- Dependencies: pyyaml 6.0.4, `astral-sh/setup-uv` 10.4.2 in the workflows.

## 0.4.0 (2026-11-14)

Bodies that do not pass through things, and people who move like themselves. The clay engine has a name:
**Sultan**, after Ibrahim Sultan, who made Clayvoyant (`sastudio --version` says it).

- **Sitting, worked out.** Every seat is measured from its own geometry where somebody sits on it: the height of its
  surface, its front edge, what stands under it, its backrest, a table over the knees, a desk's panel in front of
  them. How a body sits there is worked out from that body's own legs (`engine/clay/body.py`): thighs on the seat,
  knees past its edge, feet on the floor in front of what is under it, toes down when short legs cannot reach, a
  cushion pressed in under the weight. The `home_desk` sofa no longer swallows legs (#28).
- **Getting to a seat.** People walk in standing, turn with small steps where there is room, step back and lower;
  getting up is the same in reverse, and somebody seated who is sent somewhere stands up first. Somebody blocked on a
  seat who walks in used to sit down for the whole walk.
- **Feet.** A foot on the floor never moves or turns until it lifts. Every walk, turn and stop starts from where the
  feet actually are, so a route with corners, or a change of mind halfway, carries the stride on instead of
  re-planting the feet (a foot used to jump up to 20 cm along the floor where one leg of a route met the next). A
  planted foot keeps its direction and turns in the air; a tilted shoe rolls on whatever part of its sole is lowest; a
  turn on the spot goes in pairs of steps of at most 60 degrees (more put one foot where the other stood); every
  footfall is planned clear of the other foot and a stepping foot goes round the standing one; a corner is a step turn
  (the foot on the side turned to steps out first) and setting off behind turns on the spot first; sitting down, one
  foot steps back and then the other, never both at once, the same foot first all the way down, and a foot turns to
  the seat only while it is lifted. Seated feet draw back from a table's foot in front of them,
  flat or on the toes, and under a chair where its legs leave room. Walks keep room for the legs and their stride. A room with no door has a way in at each side.
- **Standing room.** A standing place too close to furniture or to someone else is moved the least distance that
  clears it, never out of the room; the log says so. The `sofa_side` mark of `home_desk` stood inside the sofa's arm.
- **Arms and hands.** Elbows, forearms and hands stay outside the body; seated, hands rest on the thighs; a hand on
  the face rests on that head, its hair and its glasses, and a hand that is not on the face keeps out of them (a
  gesture near the face as the head bows in a laugh went into it); a carried mug or phone sits against the fingers; hands come
  off a laptop before it is closed; forearms clear the stomach of whoever they belong to; a carried thing never goes
  into the body carrying it; clasped hands and palms
  together touch instead of fusing, and a hand resting close to the other arm stays out of its sleeve; a ponytail stays off a chair's back. Two desks put their modesty panel where the
  sitter's knees go.
- **Checked before anything is drawn.** Every drawing of a shot is posed and measured before it is filmed
  (`engine/clay/contacts.py`): against the set, the props, the other people and the body itself away from its
  joints, and between one drawing and the next; what holds each body up (its feet within 5 mm of what is under them,
  or its seat on the seat) and whether a standing foot slides (5 mm a frame), the measures motion research uses for
  physical plausibility. A shot that fails is refused, with who, which part, in what and when;
  `sastudio film --allow-intersections` films it anyway and still lists them.
- **`sastudio check PROJECT`** poses every planned shot and measures it without drawing (`--filmed` for the last
  filming); `tools/check_contacts.py` uses the same probe, checks every drawing by default and fails when Blender does
  not finish.
- **Habits.** `look.acting` takes a `manner` (calm, confident, nervous, lively, reserved, warm, stern), an `age`
  (young, adult, older) and `gaze`, `blink`, `smile`, `gestures`, `reaction`, `stride`. Longer legs take longer steps.
  What a speaker's hands do follows how the line is said; listeners nod as far as they agree; `laugh` is a gesture;
  a phone being read is read.
- **Eyes.** Blinking follows what a person is doing: about 17 a minute at rest, 26 talking and 4.5 reading or
  typing, scaled by their habit; a listener blinks as a line ends; a speaker looks away as most lines begin and is
  back on the listener before the end. Every shot of a scene blinks at the same moments.
- **[docs/RESEARCH.md](RESEARCH.md)** credits the published measures and studies the engine follows, and where.
- **The set itself.** Every loose thing a set puts down rests on what is under it and keeps out of everything else on
  that surface (a cup on the cafe table stood partly inside the laptop beside it; books stood in the office printer; the office
  cabinet stood where the second desk's chair is pushed back, so whoever sat there got up with a leg in the seat);
  furniture rests on the floor; the set is measured against itself before filming.
- **A sofa and a bench seat two**, side by side, each measured at their own place.
- **Staging a body cannot do** is reported by `sastudio validate`: two people on one mark, a seat already taken,
  typing away from a desk, a line spoken after its speaker walked out, an imported model sent to sit.
- **The shot cache** is keyed by the engine's code as well as `ENGINE_VERSION` (now 11): a forgotten bump can no
  longer leave stale shots behind.
- **Hands keep to their owner.** A gesture made beside somebody (open palms next to a person on a sofa, an arm swinging
  past someone on a bench) ends short of their body, their head and their arms; folded arms lie one on the other; a
  body comes down onto a hard seat exactly, measured where it rests, never hovering over it.
- **A new direction replaces the old plan.** Told to get up, or sent somewhere else, before arriving, somebody no
  longer walks two plans at once or sits down after being sent away: the rest of the route, the turn, the sit and the
  door it would have opened are dropped, and the log says so. Sent back the way they came mid-stride, a walker stops,
  turns on the spot and walks back.
- **Chairs fit the legs.** A chair is drawn in only as far as the legs let it, when a table's foot or edge would meet
  the knees or the feet.
- **Hair bends.** A ponytail against a wall lies on it instead of passing through it.
- **Carried things and moving hands.** A mug or a phone is in the hand once the fingers have closed round it, and is
  fitted to them only from the drawing it appears in (fitted while still hidden, it came into the closed fingers a
  centimetre deep); a hand never goes through a table's edge between one drawing and the next.
- **Room for people side by side.** Standing room counts the hands hanging at a body's sides, two seated side by side
  sit a shoulder's width apart, and heels come up on a high seat only once it carries the weight.

### Sound

The film now sounds like what it shows ([docs/SOUND.md](SOUND.md)).

- **What happens is heard.** Every footstep where a foot comes down, on what it comes down on; a body arriving on a
  seat or leaving it; a chair drawn in; a door's latch, swing and shut; a laptop's lid; hands typing. Read from the
  scene's own plan, once per scene, so a sound lands on the drawing that shows its cause and is never played twice
  by two shots. Nothing is added because of a word in the dialogue.
- **Cues** for what no motion makes (a phone ringing or buzzing, a message, a knock, your own file), at a moment of a
  line: `direction.sound.cues`.
- **Rooms and their air.** Effects ring in a room the size of the set (Sabine's formula from its real dimensions);
  every place has its room tone, made the length of the scene, never looped, crossfaded at a change of place.
- **Music** from one file or many, per scene or under the whole film, matched in loudness, faded and crossfaded,
  dipping under speech by an envelope with look-ahead and hold that cannot pump. `render.music` still works.
- **Mastered and measured as heard.** -16 LUFS and -1.5 dBTP by default (`sound.master`), with a look-ahead true-peak
  limiter; the encoded film is measured again and mastered again if the codec pushed a peak over. The manifest
  says what the film measures, and says so when a target is not met.
- **Your own recordings** by kind (`sound.library`), and `sastudio sounds install kenney` for Kenney's CC0
  footsteps and doors, checked against pinned checksums; nothing is ever downloaded while filming.
  `sastudio sounds list` and `sastudio sounds preview` name and play every sound.
- Changing only the sound films nothing again: the scene's events are read once and kept.
- numpy is now a dependency of the base package (the sound engine is written with it).
- **`examples/held-door`**, a new sample: two scenes whose sound is all made from what happens in them. Nineteen Thirty
  is filmed again in English (`docs/media/nineteen-thirty.en-IN.mp4`).

### Fixed

- A shot on one person could be filmed through somebody else: at the Held Door reception, the shot on Sana stood
  straight out from her face, with Nadia's head between it and the lens. The camera now walks round the subject to the
  nearest place where the face is clear (`engine/clay/film.py`, `in_the_way`).
- A walking foot could hover a few millimetres over a floorboard. A foot rests on the highest board under it, and the
  boards stand up to 6 mm prouder than each other: as the heel rose on a high board, the ball turned over a lower one,
  and for a drawing neither foot touched anything, so the check refused the shot. The foot nearest the floor now comes
  down onto what is under it for that drawing, measured exactly as the check measures it (`Probe.hovering`).
- A shot on somebody who had turned round more than half a circle since the scene began was filmed from behind them:
  their turns kept counting past pi, and the camera, which stands on the side a face is turned to, took the wrong side.
- On Python 3.11 a film with real voices (Kokoro, your own recordings, a paid voice) stopped while preparing its first
  line, in every release since 0.1.0: the trimmed take is written as 24-bit audio, which FFmpeg stores with an
  extensible header, and Python's own `wave` module reads those only from 3.12. The package now reads WAV headers
  itself, integer, float and extensible alike, on every supported Python. Films made with the placeholder voices
  were not affected, which is why it went unseen; the new sound tests found it on CI.

## 0.3.2 (2026-11-12)

On PyPI: `pip install clayvoyant`. The README's pictures and links now work on the package page, and
the package's changelog link points to `docs/CHANGELOG.md`. The code is the same as 0.3.1; the films
stay on the 0.3.1 release.

## 0.3.1 (2026-11-12)

Films for India, ready to forward.

- **`sastudio share PROJECT`**: the film laid out for a phone held upright (720x1280): the organisation and title at
  the top, the film across the middle over a blurred copy of itself, each line's words below it in large type in its
  own script, and where to report along the foot; encoded under `--max-mb` (15 MB by default). It also leaves the
  film without subtitles in the picture, with its `.srt`, in `build/clean/`. Every voice and filmed shot is reused.
- **Hindi in Roman letters (`hi-Latn`).** List `hi-Latn` in `project.languages` and that film is the Hindi film (same
  lines, same voices, same filmed shots) with every word on screen in Roman letters, the way people type Hindi on a
  phone: subtitles, titles, key points, posters, phone captions. Nothing is written twice: the Devanagari lines are
  spelled out (`text/romanize.py`), borrowed English words come back as English from a list anyone can extend
  (`data/romanize_hi.json`), and a line can carry its own Roman text (`translations: { hi-Latn: "..." }`). The
  `india` template and Nineteen Thirty now make three films: English, Hindi, and Hindi in Roman letters.
- Nineteen Thirty filmed in three languages (`docs/media/nineteen-thirty.*` and the release). Known issue: on the
  `home_desk` sofa a seated character sinks into the cushion (`tools/check_contacts.py` counts it; #28).
- `tools/make_showcase_media.py` takes `--lang`, `--name` and `--no-gif`, so any sample film gets a sheet.
- `sastudio share --each` makes one phone clip per scene (the india template's Hindi clips are 4.5 to 7.3 MB each);
  `--scenes a,b` only the scenes named.
- `--version` prints the project's name; the command's description says what it makes.
- `project.title_translations` and `subtitle_translations`: a film opens on its title in its own language (the Hindi
  films open on "ज़रा ठहरिए" and "1930"); the organisation's name on the opening card follows its translation too.
- The closing card ends on the reporting portal in large type when the reporting address is still a placeholder
  and the portal is real (the `india` template ends on cybercrime.gov.in, never on help@example.com).

## 0.3.0 (2026-11-12)

### Solid contact

- **Nothing passes through anything.** Feet come down on the real surface under the whole sole (floor,
  rug, a table's base); a seated body rests on the seat and its thighs on the cushion; hands laid on a
  table rest on its top, with the forearms clear of its edge; feet and shins are moved out of chair
  bases and table feet; a gesturing hand is nudged out of a mug or a machine. Every correction is
  measured on the posed geometry and kept for that seat, table or spot.
- Chairs are shallower than a thigh is long, so knees clear the front edge.
- People walk around furniture: each walk is routed on a top-down map of the set (a body's width kept clear of
  every table, chair and counter), and an entrance starts early enough for the longer way round.
- Chairs move: pulled back for somebody about to sit, drawn in as they sit, pushed back as they stand. People come
  to a chair from its side and stand up a little behind where they sat.
- Walks keep a body's width from everything solid where there is room, and never less than the body itself.
- A carried mug is held in a cupped hand and a phone being read lies along the palm; neither passes through the hand.
- `tools/check_contacts.py PROJECT` reports any character triangle inside the set or another
  character, frame by frame, and fails if there is one. The sample film: 0 in 116 sampled drawings.
- The sample film is filmed again with all of it ([watch](https://cdn.jsdelivr.net/gh/xIBBAx/clayvoyant@8cb3c0a/docs/media/the-fast-one.mp4)).

### For India

- **`sastudio init --template india`**: five scenes, six characters, English and Hindi. "Digital arrest" on a
  video call, a UPI collect request that wants a PIN, a caller who needs an OTP, an electricity-bill message with an
  app to install, a customer-care number from the top of a search. Every scene names the I4C, RBI or DoT advisory its
  advice follows. A template that brings its own scenes no longer receives the starter's.
- **Nineteen Thirty** (`examples/nineteen-thirty`): the digital-arrest scene as a film of its own, in both languages.
- **Lip sync reads nine Indian scripts.** Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu, Kannada and Malayalam
  are read through the Devanagari table they share a layout with, so recorded or Sarvam lines in those languages
  move the mouth. A vowel sign or virama no longer splits a word (it closed the mouth mid-word in Hindi too).
- **Subtitles and cards in those scripts** use bundled Noto Sans fonts (SIL OFL), which also carry Latin.
- [Films for India](INDIA.md): the template, its sources with links, the languages, a checklist.
- **`sastudio posters PROJECT`**: each scene's lesson as a printed page (A4 or Letter, 300 dpi PNG) and one PDF per
  language: the organisation's name and colours, the topic, the headline, the key point, the scene's people, and
  where to report. For notice boards, classrooms and WhatsApp forwards. Drawn figures are drawn again once
  (`FIGURES_VERSION` 2) so shirts take their colour.

### Characters, sets and planning

- Nobody is framed before they walk in: shots before an entrance line leave that person out (an over-the-shoulder
  past someone not yet in the room showed an empty spot).
- `home_desk` has a `sofa_side` mark, to stand and talk to whoever is on the sofa.
- The knit vest's ID card and lanyard are an extra (`extras: [lanyard]`), not part of every vest.
- The clay kurta ends straight above the tops of the legs; it used to curve between them like a bodysuit, with the
  thighs showing through its front.
- A `shirt` outfit is drawn in `outfit.color` by the drawn styles too, as the clay sculptor makes it.

### Writing

- **`sastudio brief PROJECT "idea"`** prints a writing brief for a person or any chat assistant: the cast, the
  places and their marks, the acting vocabulary, the format with a complete example, and the rules the validator
  applies, all read from the validator's own tables. [Writing with an assistant](WRITING_WITH_AN_ASSISTANT.md).
- [Why Clayvoyant exists](WHY.md): who it is for, what it costs, how it compares.

### Clay films

- **`sastudio film`** makes the whole film in clay stop motion with one command: voices, sculpted
  characters, sets, cameras, light, lip sync, subtitles. `sastudio motion` is a silent preview of
  one scene or shot.
- **The clay engine is part of the package** (`src/sastudio/engine`): characters sculpted from
  signed-distance forms and marching cubes, an anatomical arm and hand rig with fingers, a
  21-control face, clay, cloth and skin materials.
- **Any described character is sculpted.** `look.design` now drives the clay figure as well as the
  drawn ones, with `body` (build, height), `face` sliders, `acting` (energy, looseness, posture,
  pace) and `clay` overrides. New garments (shirt, sweater, hoodie, kurta, zip jacket, knit vest),
  hair (short, long, ponytail, headscarf, bald), beards, moustaches and a bindi.
- **Acting**: walking on planted feet, sitting, more than forty gestures, twenty-one feelings,
  listener reactions, eyes that lead the head, speech in the body, mugs and phones in the hand,
  typing with hands on the desk, walking to a mark (`go:`), entrances through a door that opens,
  business under way as a scene opens.
- **Eight sets built by code**: office, reception, meeting room, home, cafe, corridor, street,
  classroom; morning, day, evening and night; your palette and name on the walls.
- **Scenes open on a filmed shot** with the title over it: establishing push-in, door reveal,
  follow an object, match cut, fade from black.
- **Shots are cached by what can affect them** and resume at the first missing drawing.
- **The camera can be placed by hand**: a shot takes an exact `position` and `aim`; otherwise it is
  framed from where the people really are and follows a subject who walks, stands or sits.
- **Guests**: imported glTF, FBX and OBJ characters act in clay scenes; they are grounded by their
  real geometry and stored animation is removed. Characters export to GLB, FBX, OBJ and `.blend`.
- **Cutting inside a line.** A shot can cover a `part` of one line, and the cut lands on the
  nearest drawing where the speaker's mouth is at rest. Left alone, the planner cuts to the
  listener part way through long lines (`direction.reactions: false` turns it off), the listener's
  answer opens a size wider, and a short sharp line gets an extreme close-up. `reaction` and
  `extreme_close_up` were declared before but could never be chosen.
- **Props that move on a track**: `direction.props` opens and closes laptops, slides, turns, hides and
  shows things on the set at a moment of a line.
- **Dressing that moves**: `direction.dressing: [steam, birds]` puts vapour over the hot drinks and
  birds across the sky outside, built by code, each on its own clock.
- **An insert on a prop is filmed** (`camera: insert, who: [laptop]`) with the line heard over it.
  Before, such a line was skipped without a word and fell back to the drawn style.
- **People turn to the person they talk to.** Standing marks pinned everyone's body to the lens, so
  in the sample Tara stood square to the camera while talking to Bashir behind her; now a standing
  person turns towards whoever matters (seats still face their table).
- **Framing**: a shot no longer shows the back of the speaker's head (an over-the-shoulder from
  behind a listener who stands upstage becomes a two-shot or a medium), and everyone a shot is on
  stays inside the frame however near the lens they sit.
- `examples/the-fast-one`: an original two-scene short made entirely by these commands.

### Reliability

- A hung Blender is stopped: the time limit and a stall watchdog (no new drawing for 20 minutes)
  are enforced while reading its output. Before, a Blender that hung without writing blocked forever.
- A shot whose Blender crashes or hangs is started once more from its first missing drawing; an
  error in the engine's own code is not retried.
- Blank drawings (one flat colour, or unreadable) are thrown away and drawn again; a shot that stays
  blank fails with a message.
- No Blender outlives sastudio: Ctrl+C and `kill` stop it, and on Linux even `kill -9` does.
- `sastudio clean <project> --shots` lists filmed shots that nothing uses any more, with sizes, and
  deletes them only with `--yes`. A shot renumbered by an edit is found by its content and reused.
- `sastudio motion --out` accepts a folder.
- Tests: any internet connection from the test process fails the test; tests that need FFmpeg or
  Blender skip with a reason when it is missing (one used to fail); a real two-drawing clay render
  runs when Blender is present.

### Voices

- **`kokoro`**: a free neural voice that runs on your computer (British and American English,
  Hindi), with phoneme timings used for lip sync. `sastudio voices install kokoro`.
- **`recorded`**: your own recordings, one file per line.
- `--voices kokoro|recorded|offline` uses one free provider for a whole render.

### Changed

- New optional extras: `clay` (numpy, scipy, scikit-image) and `voices` (kokoro-onnx).
- The mark is now sculpted by the engine: a thumbprint in clay whose whorl is an eye.


- `sastudio init` takes your organisation's details: `--org`, `--short-name`, `--email`,
  `--report-url`, `--style` and `--logo` (any image, saved as PNG). Every option is checked before
  anything is created, values are written safely (quotes, Hindi and other scripts), and the
  template's explanatory comments stay. A plain `init` now says which reporting contacts are
  still placeholders.
- `.gitignore` keeps local editor and AI-agent settings (`.claude/`, `.cursor/`, `.codex/` and
  others) out of the repository.

## 0.2.0 (2026-11-10)

### Characters in four styles

- **v1 sketch, v2 flat, v3 cut-out** are new drawn styles, made by this tool from scratch at render
  time (`src/sastudio/render/figures.py`; no image files, nothing downloaded). **v4 clay** is the
  bundled clay portraits and stays the default, so existing projects render exactly as before.
- In the drawn styles **the speaker talks and blinks**: the mouth follows the voice's loudness, or
  the letters of the subtitle when the voice is the silent placeholder (Devanagari vowels
  included), animated on twos. Bodies stay still and cards still cut.
- **Describe a character in text** with `look.design`: skin, hair (10 styles including a
  headscarf), outfit (blazer, suit, jacket, shirt, sweater, kurta), shoes, and extras such as
  glasses, beard, bindi or earrings. No drawing skills or image files needed.
- `render.character_style` sets the style for the film; `look.style` overrides it per character.
- `sastudio characters my-film --sheet cast.png` draws the cast in every style before you render.
- Figures are drawn once per design and kept in `.studio/work/figures`; drawing is deterministic.
- `examples/quillmere` now renders in the cut-out style, with Kabir described in a kurta.

### Safer finished films

- `render --preset final` refuses a film whose reporting email or URL is still a placeholder on a
  reserved example domain (`example.com`, `.example`, `.test`, ...), because a shared film cannot be
  corrected. `validate` shows them as notes (not warnings, so `--strict` is unchanged) and draft and
  preview renders record them in the manifest. `--allow-placeholder-contacts` allows a demo film.

### Releases

- The release workflow now only tests and builds the packages; the maintainer creates each release
  under their own name from those files (CONTRIBUTING.md, "Releasing").

## 0.1.0 (2026-11-09)

First public version. Install it from this repository; it is not on PyPI yet (see below).

### What it makes

Captioned training films built from cards: a still portrait of whoever is speaking, every line in
large on-screen text, key-point cards, title and closing cards, and hard cuts between them. The
characters are not animated in this version. Each film comes with SRT and WebVTT subtitles, a
plain-text transcript and a manifest with SHA-256 checksums.

### Included

- Project format version 1: organisation, characters, scenes, voices, speech rules and render
  settings in `studio.yaml`, checked against a JSON schema plus semantic checks (speakers,
  tokens in every language, scene dependencies, paths, voices).
- Dialogue templates with stable character ids, display vs spoken names, pronouns, gendered
  grammar choices, language-specific name forms and per-language organisation fields.
- On-screen labels the renderer adds itself ("Key point", the closing prompt, scene topics) can be
  set per language in `project.labels`; English and Hindi are built in.
- Voice providers: Sarvam (bulbul:v2, v3, v4-flash), ElevenLabs (v2/v3/v4 and Flash models),
  and a free offline provider (espeak-ng or timed silence). Content-addressed cache, budget
  limits, retries with backoff, an append-only ledger, and no paid request without `--live`.
  The Sarvam and ElevenLabs adapters are tested against recorded responses; no live request was
  made for this release.
- `--voice-fallback offline` renders lines that have no generated audio yet with a labelled
  placeholder, so a project that uses a paid voice can still be previewed for free.
- Pronunciation export for ElevenLabs (rules JSON, PLS) and Sarvam (dictionary JSON).
- Cards renderer for any computer (no GPU), with five clay-style character portraits designed for
  this project.
- Films are tagged BT.709 with FFmpeg 6 through 9 (FFmpeg 9 takes colour tags from frames, not
  encoder options; found by the Windows CI run).
- Frame-exact audio, loudness levelling, SRT/WebVTT subtitles, transcripts, manifests checked
  with ffprobe, and scene-level incremental re-rendering.
- Templates: starter (12 scenes, English), short (3 scenes, English and Hindi), education; a worked
  example in `examples/quillmere` (3 scenes: a new brand, a renamed character, English and Hindi).
- `sastudio doctor` finds NVIDIA GPUs under WSL2, where `nvidia-smi` is not on PATH.
- Robustness: `validate` opens every image so a damaged logo or portrait fails early; stored scene
  videos are checked before reuse and damaged ones are rendered again; permission and disk-full errors
  are explained instead of shown as tracebacks; output stays UTF-8 on Windows consoles and pipes.
- Documentation for installation, configuration, scenes, characters, voices, API keys,
  rendering, architecture, troubleshooting and a glossary.
- `tools/make_reference_media.py` rebuilds every reference film, the README stills and
  `docs/media/film/VERIFY.md` from this repository alone.
- CI on Ubuntu and Windows (Python 3.11-3.13) including a render from the built wheel, secret
  scanning, a dependency audit, Dependabot for GitHub Actions and the uv lock file, and a
  tag-driven draft-release workflow.

### Reference media

The release page has the 12-scene starter film (1920x1080, about 14 minutes), a trailer and the
worked example in English and Hindi, with subtitles and checksums. Their voices are the offline
placeholder, which is silent: the dialogue is in the on-screen text and subtitles.

### Not included

- The clay renderer's Blender engine. `--renderer clay`, `render.renderer: clay` and
  `sastudio clay` stop with a clear message. The character portraits ship as images.
- Publication on PyPI. The publishing workflow exists but is manual and has not been run.
- Live-tested Sarvam or ElevenLabs integration, a graphical editor, macOS testing.

### Security

- Requires Pillow 13.0 or newer: Pillow 12.3 has published vulnerabilities in image decoding,
  and project images are untrusted input.
