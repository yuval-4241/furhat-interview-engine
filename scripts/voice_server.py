"""The robot's local voice: a small BlueTTS server for the interview skill.

Researcher decision 2026-12-12 (docs/superpowers/specs/2026-12-12-local-bluetts-voice-design.md):
the robot speaks with BlueTTS (BlueV3) on this Mac instead of Gemini TTS -- no quota, no
network. Our own server instead of BlueTTS's ready one, because unvoweled Hebrew reads
differently per gender (למדת: lamadta to a man, lamadt to a woman) and only the Hebrew
pronunciation model (RenikudPlus) can be told who speaks and who listens; BlueTTS's server
doesn't pass that on.

Runs in BlueTTS's own environment (Python 3.12+), not the Engine's venv:

    uv run --project ~/Documents/GitHub/BlueTTS python scripts/voice_server.py

Started by scripts/voice_server.sh (the `engine` shortcut). The skill (GoogleTts.kt) posts
each sentence to POST /v1/audio/speech as JSON {input, voice, speaker_gender,
listener_gender} and gets a 16-bit mono WAV back. GET /health answers once the model is
loaded and warmed up.
"""
import json
import os
import struct
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np

BLUETTS_DIR = os.path.expanduser("~/Documents/GitHub/BlueTTS")
BUNDLE = os.path.join(BLUETTS_DIR, "bluev3_onnx")
HOST, PORT = "127.0.0.1", 8767

VOICES = ("maya", "noa", "lily", "tamar", "shira", "yael", "emma", "sara",
          "adam", "daniel", "david", "jonathan", "ethan", "michael", "ariel")

# RenikudPlus's speaker ids: 0 unknown, 1 male, 2 female.
_GENDER_IDS = {"male": 1, "female": 2}


def gender_id(gender) -> int:
    """RenikudPlus's id for a gender ('male' / 'female'); anything else is unknown (0)."""
    return _GENDER_IDS.get(gender, 0)


def parse_request(body: dict) -> tuple:
    """(text, voice, speaker id, listener id) from a speech request; ValueError if unusable."""
    text = (body.get("input") or "").strip()
    voice = body.get("voice")
    if not text:
        raise ValueError("no input text")
    if voice not in VOICES:
        raise ValueError(f"unknown voice {voice!r}")
    return text, voice, gender_id(body.get("speaker_gender")), gender_id(body.get("listener_gender"))


def wav_bytes(samples: np.ndarray, rate: int) -> bytes:
    """A 16-bit mono WAV of float samples in [-1, 1] (louder ones are clipped)."""
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    header = (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVE"
              + b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
              + b"data" + struct.pack("<I", len(pcm)))
    return header + pcm


class Voice:
    """BlueTTS with every voice loaded once; one synthesis at a time (the G2P's genders are
    set per sentence on the shared model, so two at once would mix them up)."""

    def __init__(self):
        from blue_onnx import BlueTTS, load_voice_style  # BlueTTS's environment only

        voice_file = lambda v: os.path.join(BUNDLE, "voices", f"{v}.json")
        self.tts = BlueTTS(onnx_dir=os.path.join(BUNDLE, "onnx"), style_json=voice_file("david"))
        self.styles = {v: load_voice_style([voice_file(v)]) for v in VOICES}
        self.lock = threading.Lock()

    def wav(self, text: str, voice: str, speaker: int, listener: int) -> bytes:
        with self.lock:
            g2p = self.tts.tts.g2p
            g2p.speaker, g2p.target_speaker = speaker, listener
            samples, rate = self.tts.synthesize(text, lang="he", style=self.styles[voice])
        return wav_bytes(np.asarray(samples, dtype=np.float32), rate)


def handler(voice: Voice):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _error(self, code: int, message: str) -> None:
            self._send(code, json.dumps({"error": message}).encode(), "application/json")

        def do_GET(self):
            if self.path == "/health":
                self._send(200, b'{"status":"ok"}', "application/json")
            else:
                self._error(404, "not found")

        def do_POST(self):
            if self.path != "/v1/audio/speech":
                return self._error(404, "not found")
            try:
                length = int(self.headers.get("Content-Length", 0))
                request = parse_request(json.loads(self.rfile.read(length).decode("utf-8")))
            except (ValueError, json.JSONDecodeError) as e:
                return self._error(400, str(e))
            try:
                self._send(200, voice.wav(*request), "audio/wav")
            except Exception as e:  # a synthesis failure: the skill falls back to the robot's voice
                self._error(500, f"{type(e).__name__}: {e}")

    return Handler


def main() -> None:
    voice = Voice()
    voice.wav("שלום, נעים מאוד.", "david", 1, 0)  # warm-up: loads the Hebrew G2P (~6 s) now, not on the first line
    print(f"[voice_server] BlueTTS ready on http://{HOST}:{PORT}", flush=True)
    HTTPServer((HOST, PORT), handler(voice)).serve_forever()


if __name__ == "__main__":
    main()
