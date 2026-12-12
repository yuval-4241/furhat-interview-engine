# Local BlueTTS voice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The robot speaks Hebrew with the local BlueTTS voice `blue-david` instead of Gemini TTS, with no quota and no network.

**Architecture:** BlueTTS's own OpenAI-compatible server runs on the Mac (port 8767). The interview skill's `GoogleTts.kt` gets a third path: a `blue-<name>` voice is synthesized by that server, then cached, resampled to 16 kHz and lip-synced exactly like Gemini. The Engine only learns the new voice names and their gender.

**Tech Stack:** BlueTTS (BlueV3 ONNX, Python 3.12+ via `uv`), Kotlin skill (Java 8 launcher, `java.net`, `org.json`, JUnit 5), Python Engine (`config.py`, pytest), zsh.

**Spec:** `docs/superpowers/specs/2026-12-12-local-bluetts-voice-design.md` (incl. its "Revision: option D" section)

> **Revision (option D, after Task 2):** Tasks 1–3 done as written. Task 3b and the changed Task 4 below replace BlueTTS's ready server with our own `scripts/voice_server.py`, which passes the speaker's and listener's gender to the G2P.

## Global Constraints

- Server: `http://127.0.0.1:8767`, localhost only. Endpoint `POST /v1/audio/speech`, body `{"model":"bluev3","input":<sentence>,"voice":<name>,"response_format":"wav","language":"he"}`; answer is a 16-bit mono WAV at the model's rate (44.1 kHz). `GET /health` → `{"status":"ok",...}` when loaded, 503 while loading.
- Voice name pattern in the skill: `^blue-[a-z]+$`.
- Cache key for a blue line: `sha1("BlueV3|<voice>|<text>")` — never collides with Gemini/Cloud keys.
- Timeouts as Gemini: connect 5000 ms, read 20000 ms.
- Server down or error → the synthesis future fails → robot's own voice (existing `TTS_WAIT_S` fallback). No retry.
- Gemini and Google Cloud paths stay unchanged.
- BlueTTS lives in `~/Documents/GitHub/BlueTTS`, outside both repos. Never commit model files.
- Never start the Engine (the researcher runs it). Starting the BlueTTS server by hand for the checks is fine.
- Male: adam, daniel, david, jonathan, ethan, michael, ariel. Female: maya, noa, lily, tamar, shira, yael, emma, sara.

## Review Focus

1. Server not running when a session starts → every line must fall back to the robot's voice within `TTS_WAIT_S`, never hang (connect timeout 5 s < 12 s).
2. Server still loading (503) → treated as an error, same fallback.
3. The 44.1 kHz WAV → `Wav.to16k` must produce 16 kHz (the existing resampler handles any rate; check the cached file's header once in Task 3).
4. The shortcut run twice (server already up) → must not start a second server or fail.
5. Hebrew text in the JSON body → UTF-8 both ways (the body is written with `Charsets.UTF_8`).

---

### Task 1: Install BlueTTS and check it speaks Hebrew

**Files:** none in either repo (install in `~/Documents/GitHub/BlueTTS`).

- [ ] **Step 1: Clone and install**

```bash
cd ~/Documents/GitHub && git clone https://github.com/maxmelichov/BlueTTS && cd BlueTTS
uv sync --extra server
uv run hf download notmax123/BlueV3-onnx --include "onnx/*" --include "voices/*" --include "frontend/*" --local-dir bluev3_onnx
```
Expected: `bluev3_onnx/onnx/` and `bluev3_onnx/voices/david.json` exist. (If `hf` isn't in the env, use `huggingface_hub.snapshot_download` with the same patterns.)

- [ ] **Step 2: Start the server and check health**

```bash
uv run python examples/openai_server.py --bundle bluev3_onnx --host 127.0.0.1 --port 8767 > /tmp/bluetts.log 2>&1 &
curl -s localhost:8767/health
```
Expected (after loading, retry a few times): `{"status":"ok","model":"bluev3","sample_rate":44100,"voices":15}` (or similar; record the real rate).

- [ ] **Step 3: One Hebrew sentence**

```bash
curl -s localhost:8767/v1/audio/speech -H 'Content-Type: application/json' \
  -d '{"model":"bluev3","input":"שלום, נעים מאוד. ספר לי קצת על עצמך.","voice":"david","response_format":"wav","language":"he"}' -o /tmp/blue_test.wav
file /tmp/blue_test.wav
```
Expected: `RIFF (little-endian) data, WAVE audio, Microsoft PCM, 16 bit, mono 44100 Hz`; time the request (first call downloads RenikudPlus ~310 MB, later ones should take well under 2 s).

### Task 2: Gender listening check (researcher's decision point)

**Files:** scratchpad only.

- [ ] **Step 1: Synthesize the check lines** with `voice: david` into the scratchpad, one WAV per line, named `NN_<listener>.wav`:

Male listener: `שמח לפגוש אותך, מה שלומך?` · `איך מצאת את המשרד?` · `ספר לי על מקרה שבו טעית.` · `ומה למדת מזה?` · `אני מבין, תודה ששיתפת.`
Female listener: `שמח לפגוש אותך, מה שלומך?` · `איך מצאת את המשרד?` · `ספרי לי על מקרה שבו טעית.` · `ומה למדת מזה?` · `אני מבין, תודה ששיתפת.`

- [ ] **Step 2: Stop and ask the researcher** to listen (`open` the folder) and say whether שלומך / מצאת / טעית / למדת read in the right gender for each listener, and whether the voice sounds natural. Ledger her verdict. If any read wrong, the plan continues (the voice is still switchable), and the gender fix is a new design question for her, not part of this plan.

### Task 3: Skill — the `blue-` path

**Files:**
- Modify: `furhat-emotion-study/interview-skill/src/main/kotlin/furhatos/app/interviewskill/tts/GoogleTts.kt`
- Test: `furhat-emotion-study/interview-skill/src/test/kotlin/BlueTtsTest.kt`

**Interfaces:**
- Produces: `GoogleTts.isGoogleVoice("blue-david") == true`; `GoogleTts.blueBody(text: String, voice: String): JSONObject`; `GoogleTts.cacheName(text: String, voice: String, style: String): String` (`<sha1>.wav`).

Before starting: the skill repo has an uncommitted change to `GoogleTts.kt` (Gemini lite model, researcher decision 2026-11-24). Commit it alone first: `git commit -m "Interview skill: Gemini lite TTS model, model in the cache key"`.

- [ ] **Step 1: Write the failing tests** (`BlueTtsTest.kt`)

```kotlin
@Test fun `blue voices are skill voices`() {
    assertTrue(GoogleTts.isGoogleVoice("blue-david"))
    assertFalse(GoogleTts.isGoogleVoice("blue-"))
    assertFalse(GoogleTts.isGoogleVoice("blue-David"))
}
@Test fun `the request asks for a Hebrew wav in that voice`() {
    val b = GoogleTts.blueBody("שלום", "blue-david")
    assertEquals("שלום", b.getString("input")); assertEquals("david", b.getString("voice"))
    assertEquals("wav", b.getString("response_format")); assertEquals("he", b.getString("language"))
}
@Test fun `a blue line is cached apart from the same line in another voice`() {
    val s = GoogleTts.geminiStyle(null, null)
    assertNotEquals(GoogleTts.cacheName("שלום", "blue-david", s), GoogleTts.cacheName("שלום", "gemini-Charon", s))
    assertNotEquals(GoogleTts.cacheName("שלום", "blue-david", s), GoogleTts.cacheName("שלום", "blue-adam", s))
    assertEquals(GoogleTts.cacheName("שלום", "blue-david", s), GoogleTts.cacheName("שלום", "blue-david", GoogleTts.geminiStyle("male", "female")))
}
```

- [ ] **Step 2: Run to see them fail**

Run: `cd ~/Documents/GitHub/furhat-emotion-study && JAVA_HOME=$(/usr/libexec/java_home -v 11) ./gradlew :interview-skill:test --tests BlueTtsTest`
Expected: compilation FAIL (`blueBody`, `cacheName` unresolved).

- [ ] **Step 3: Implement in `GoogleTts.kt`**

- `BLUE_VOICE = Regex("^blue-[a-z]+$")`, `BLUE_API = "http://127.0.0.1:8767/v1/audio/speech"`; `isGoogleVoice` also matches `BLUE_VOICE`.
- `cacheName(text, voice, style)`: the existing key logic moved out of `synthesize` (Gemini: `"$GEMINI_MODEL|$voice|$style|$text"`, Cloud: `"$voice|$text"`), plus blue: `"BlueV3|$voice|$text"` (no style: BlueTTS ignores it).
- `blueBody(text, voice)`: the body from Global Constraints, voice without the `blue-` prefix.
- `blueRequest(text, voice): ByteArray`: POST like `geminiRequest` (same timeouts, UTF-8), non-200 → `IllegalStateException("BlueTTS <code>: <first 200 chars>")`, returns the WAV bytes.
- In `synthesize`: blue → `Wav.to16k(blueRequest(text, voice))`. Update the object's header comment with one line for BlueTTS (2026-12-12, local, no quota).

- [ ] **Step 4: Run the whole skill suite**

Run: `JAVA_HOME=$(/usr/libexec/java_home -v 11) ./gradlew :interview-skill:test`
Expected: all pass (BlueTtsTest, GeminiStyleTest, WavTest, LipSyncTest, ...).

- [ ] **Step 5: Build the skill**

Run: `interview-skill/rebuild.sh`
Expected: `Build successful!` (the researcher loads the new `.skill` in the launcher).

- [ ] **Step 6: Commit (skill repo)**

```bash
git add interview-skill/src/main/kotlin/furhatos/app/interviewskill/tts/GoogleTts.kt interview-skill/src/test/kotlin/BlueTtsTest.kt
git commit -m "Interview skill: local BlueTTS voices (blue-<name>)"
```

### Task 3b: Our voice server + genders in the skill request

**Files:**
- Create: `scripts/voice_server.py` (Engine repo; runs in BlueTTS's env)
- Test: `tests/test_voice_server.py` (Engine venv; no BlueTTS import)
- Modify: skill `GoogleTts.kt` (`blueBody(text, voice, speaker, listener)`, `cacheName` blue key `"BlueV3|$voice|$speaker|$listener|$text"`), `BlueTtsTest.kt`

**Interfaces:**
- `voice_server.gender_id(g: str | None) -> int` — "male"→1, "female"→2, else 0.
- `voice_server.parse_request(body: dict) -> tuple[str, str, int, int]` — (text, voice, speaker_id, listener_id); `ValueError` if `input` empty or voice not a known name (`VOICES`, the 15).
- `voice_server.wav_bytes(samples: np.ndarray, rate: int) -> bytes` — 16-bit mono WAV, clipped to [-1, 1].
- HTTP: `GET /health` → 200 `{"status":"ok"}`; `POST /v1/audio/speech` → 200 `audio/wav`, 400 on `ValueError`, 500 on synthesis error. Port 8767, host 127.0.0.1.

- [ ] Tests first (`gender_id`, `parse_request` incl. errors, `wav_bytes` header rate/size and clipping), see them fail, implement, pass.
- [ ] Skill: tests first — the body carries `speaker_gender`/`listener_gender` (omitted when null); the same line to a man and to a woman has different cache names; then implement; skill suite green; rebuild.
- [ ] By hand: start the server, POST the same line with listener male/female → two different WAVs.
- [ ] Commit both repos.

### Task 4: Engine — voice genders, server shortcut, docs

**Files:**
- Modify: `config.py` (`VOICE_GENDERS`)
- Create: `scripts/voice_server.sh`
- Modify: `~/.zshrc` (the `engine` alias), `CLAUDE.md` (Commands, test count), `scripts/README.md`, `SESSION_LOG.md`, `docs/literature/literature_review.xlsx`
- Test: `tests/test_voice_genders.py`

- [ ] **Step 1: Write the failing test**

```python
import config

def test_blue_voices_have_their_gender():
    assert config.VOICE_GENDERS["blue-david"] == "male"
    assert config.VOICE_GENDERS["blue-noa"] == "female"
    assert sum(k.startswith("blue-") for k in config.VOICE_GENDERS) == 15
```

- [ ] **Step 2: Run it**: `pytest tests/test_voice_genders.py -v` → FAIL (KeyError `blue-david`).

- [ ] **Step 3: Add the 15 `blue-<name>` entries** to `VOICE_GENDERS` with the genders from Global Constraints, as two comprehensions like the Gemini ones, comment "BlueTTS voices (2026-12-12), local, synthesized by the interview skill".

- [ ] **Step 4: Run**: `pytest tests/ -q` → all pass (previous 390 + 1).

- [ ] **Step 5: `scripts/voice_server.sh`** — if `curl -s -o /dev/null --max-time 1 localhost:8767/health` succeeds, print "voice server already running" and exit 0; else start `uv run --project ~/Documents/GitHub/BlueTTS python scripts/voice_server.py` with `nohup … > logs/voice_server.log 2>&1 &` (log path inside conversation_engine, gitignored `logs/`), print "voice server started". If the BlueTTS folder is missing, print where to install it and exit 0 (the Engine still runs; the robot falls back to its own voice).

Verify: run it twice → first "started", second "already running"; `curl -s localhost:8767/health` → ok.

- [ ] **Step 6: The alias** — in `~/.zshrc`, `engine` runs `scripts/voice_server.sh` before `python -m engine.engine_worker` (inside the same subshell, after `cd`). Mirror the line in CLAUDE.md's Commands block, with one sentence on the voice server and how to stop it (`pkill -f openai_server.py`).

- [ ] **Step 7: Docs** — `scripts/README.md` (the new script), `SESSION_LOG.md` (what changed; researcher's steps: reload the skill, set persona voice `blue-david`, restart `engine`), CLAUDE.md test count, and the literature record: Kolani, Melichov, Calev & Alper (2026), "Phonikud: Overcoming Phonetic Underspecification for Hebrew Text-To-Speech", Interspeech, https://arxiv.org/abs/2506.12311 — purpose: "Hebrew pronunciation behind the robot's local voice (BlueTTS uses the group's follow-up G2P, RenikudPlus)". Use openpyxl to append the row; match the sheet's existing columns.

- [ ] **Step 8: Commit (engine repo)**

```bash
git add config.py tests/test_voice_genders.py scripts/voice_server.sh scripts/README.md CLAUDE.md SESSION_LOG.md docs/literature/literature_review.xlsx docs/superpowers/specs/2026-12-12-local-bluetts-voice-design.md docs/superpowers/plans/2026-12-12-local-bluetts-voice.md
git commit -m "Local BlueTTS voice: blue-<name> voice genders, voice server script"
```

### Task 5: End-to-end check without the Engine

- [ ] **Step 1**: With the server up, synthesize one line through the skill's own path is not possible without the launcher, so check the pieces: a cached file from Task 1's WAV run through `Wav.to16k` is covered by `WavTest`; confirm by hand that `~/.interview-skill/tts-cache` gets a `.wav` + `.pho` pair after the researcher's first Live line.
- [ ] **Step 2: Researcher's steps** (list them in the final message, numbered): load the rebuilt `.skill` in the Furhat launcher; on the website admin set the persona's `furhat_voice` to `blue-david`; open a new terminal and type `engine`; run a short Live session and listen.
