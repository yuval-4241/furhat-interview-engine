# scripts/ — things you run

Run from the repo root with `python -m scripts.<name>`.

| File | What it does |
|---|---|
| `perspective.py` | Researcher-only: talk with the interviewer about a finished session (`<session_id>`, `--summary`) |
| `lexicon.py` | Approve the pending phrases of the synonym dictionary (data/emotion_lexicon.json) |
| `listening_gestures.py` | Generate and review the robot's listening gestures (`generate`, `review`) |
| `voice_server.py` | The robot's local voice: BlueTTS on port 8767, told who speaks and who listens (Hebrew gender). Runs in BlueTTS's own env, not the venv |
| `voice_server.sh` | Starts `voice_server.py` in the background unless it's running (the `engine` shortcut calls it) |

The voice server keeps running after Ctrl+C and after the terminal closes. After a change to
`voice_server.py`, stop it (`pkill -f scripts/voice_server.py`) so the next `engine` starts the new one.

**BlueTTS install (once per Mac, Apple Silicon):**

```bash
cd ~/Documents/GitHub && git clone https://github.com/maxmelichov/BlueTTS && cd BlueTTS
uv sync --extra server   # the extra is the one tested here
uv run python -c "from huggingface_hub import snapshot_download; snapshot_download('notmax123/BlueV3-onnx', allow_patterns=['onnx/*','voices/*','frontend/*'], local_dir='bluev3_onnx')"
```
