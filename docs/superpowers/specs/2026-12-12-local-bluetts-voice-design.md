# Local BlueTTS voice for the robot — design

Date: 2026-12-12. Status: approved approach (A), voice `david`.

## Why

The interviewer's voice today is Gemini TTS (`gemini-Charon`), synthesized
by the interview skill over the internet. On Tier 1 it allows 10 requests a
minute and 100 a day; when the quota runs out mid-interview the skill falls
back to the robot's own voice (AvriNeural), so the participant hears the
voice change (seen 2026-12-12, 13:33). A local voice has no quota, no
network and no cost.

## Goals

- The interviewer (and the friend, who keeps the interviewer's voice since
  `FRIEND_VOICE` is empty) speak Hebrew with BlueTTS (BlueV3), voice
  `david`, synthesized on the researcher's Mac.
- Everything around synthesis stays as it is: one request per sentence in
  parallel, the disk cache, the loudness-based lip-sync `.pho`, the audio
  server on 8766, and the fallback to the robot's own voice when no audio
  arrives within `TTS_WAIT_S` (12 s).

## Non-goals

- Removing the Google Cloud / Gemini paths. They stay; switching back is
  changing the persona's voice name on the website.
- Speaking-style or emotion control (BlueTTS has none).
- The lips-not-moving issue on the virtual robot (separate, unresolved).

## Approaches

- **A. Local BlueTTS server + a third path in the skill (chosen).**
  BlueTTS's own OpenAI-compatible server runs on the Mac; `GoogleTts.kt`
  sends sentences of a `blue-<voice>` voice to it. About 30 lines in the
  skill, one table entry in the Engine. Cost: one more background process.
- B. The Engine synthesizes in Python and sends audio to the skill.
  Rejected: changes the Engine↔skill contract and puts audio in the Engine.
- (Phonikud + Piper, considered first: one voice only, non-commercial
  licence, no server. BlueTTS uses the same group's newer Hebrew G2P,
  RenikudPlus.)

## Design

1. **BlueTTS install** — outside both repos, `~/Documents/GitHub/BlueTTS`
   (clone of github.com/maxmelichov/BlueTTS, `uv sync --extra server`,
   model bundle `notmax123/BlueV3-onnx` into `bluev3_onnx/`). Python 3.12+
   is handled by `uv`. Server: `examples/openai_server.py --bundle
   bluev3_onnx --host 127.0.0.1 --port 8767` (my call: 8767, next to the
   skill's 8765/8766; localhost only).
2. **Skill (`GoogleTts.kt`)** — a voice matching `^blue-[a-z]+$` counts as
   a skill voice (`isGoogleVoice`). Its sentences are POSTed to
   `http://127.0.0.1:8767/v1/audio/speech` (voice = the part after
   `blue-`, Hebrew), the answer is made a 16 kHz 16-bit mono WAV
   (`Wav.to16k`; convert first if the server returns another sample
   format), then cached and lip-synced like Gemini. Cache key includes
   `BlueV3` and the voice, so lines from two models never mix. Server
   down or error → the future fails → the robot's own voice, as today.
3. **Engine (`config.VOICE_GENDERS`)** — add `blue-<name>` for the 15
   voices with their gender (male: adam, daniel, david, jonathan, ethan,
   michael, ariel; female: maya, noa, lily, tamar, shira, yael, emma,
   sara), so the Engine writes the robot's lines in the male form for
   `blue-david`.
4. **Starting it** — the `engine` shortcut starts the BlueTTS server in the
   background if port 8767 is not already answering (my call: one command
   on experiment days, as today). Its log goes to a file, not the terminal.
5. **Website** — the researcher sets the persona's `furhat_voice` to
   `blue-david` (admin), as she did for `gemini-Charon`.

## Check before switching (first step of the plan)

Gemini was told "a man speaking to a woman" so unvoweled gender words
(שלומך, מצאת, שמח/שמחה) read right. BlueTTS has no such hint. Before the
switch: synthesize ~10 real robot lines with gender-dependent words, for a
male and a female listener, and the researcher listens. If they read
wrong, that is a new decision for her (e.g. adding niqqud to those words
in the Engine); this design does not cover it.

## Also

- Record in the literature files (purpose: "Hebrew pronunciation for the
  robot's voice"): Kolani, Melichov, Calev & Alper (2026), "Phonikud:
  Overcoming Phonetic Underspecification for Hebrew Text-To-Speech",
  Interspeech, arXiv 2506.12311; and BlueTTS (Melichov, MIT, GitHub) as
  the tool.
- Licence: code and models MIT (decoder OpenRAIL-M), voices CC BY 4.0 —
  fine for the thesis; credit the voices.

## Left to the builder

The exact request body and audio format the server accepts (read
`examples/openai_server.py`), timeouts (as Gemini: 5 s connect, 20 s
read), and how the shortcut checks the port.

## Revision (same day): the listener's gender — option D

The listening check (Task 2) showed BlueTTS's server reads every
gender-ambiguous word in the masculine form (למדת → lamadta, שלומך →
shlomcha), because it gets no listener gender; niqqud breaks the
pronunciation. But BlueTTS's Hebrew G2P (RenikudPlus, the bundled model) is
gender-conditioned: `speaker` / `target_speaker` (0 unknown, 1 male,
2 female). Checked on 8 robot lines: with listener = female every word came
out right (shlomech, matsat, lamadt, sheshitaft, asit, shelach, otach).

Options weighed with the researcher: (1) a Gemini voice for female
participants (quota stays, two voices across conditions), (2) David with
masculine forms (wrong for women), (C) avoid ambiguous words (changes what
the robot says), **(D) chosen: our own small server that passes both
genders per sentence.**

Changes to the design above:
- **Server (replaces BlueTTS's `openai_server.py`)**:
  `conversation_engine/scripts/voice_server.py`, stdlib `http.server`, run
  in BlueTTS's environment (`uv run --project ~/Documents/GitHub/BlueTTS`).
  Loads the 15 voices once, synthesizes one warm-up line at start (the first
  real line then takes ~0.8 s, not ~6 s). `GET /health`; `POST
  /v1/audio/speech` with `{input, voice, speaker_gender, listener_gender}`
  (genders `male`/`female`/absent) → a 16-bit mono WAV. Per request it sets
  the G2P's `speaker` / `target_speaker` (inside one lock: one synthesis at a
  time).
- **Skill**: the request body carries `speaker_gender` and `listener_gender`
  (the skill already has both for Gemini); the cache key of a blue line
  includes both genders.
- A female interviewer can be a BlueTTS voice too (e.g. `blue-noa`); which
  voice each persona uses stays the researcher's choice on the website.
