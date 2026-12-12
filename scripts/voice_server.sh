#!/bin/bash
# Starts the robot's local voice (scripts/voice_server.py, BlueTTS) in the background,
# unless it is already running. Called by the `engine` shortcut; safe to run twice.
# Stop it with: pkill -f scripts/voice_server.py
ENGINE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BLUETTS_DIR="$HOME/Documents/GitHub/BlueTTS"

# A busy or still-loading server may not answer /health within a second, so the
# process check comes first: a second copy would load the whole model again.
if pgrep -f scripts/voice_server.py > /dev/null || curl -s -o /dev/null --max-time 1 http://127.0.0.1:8767/health; then
    echo "voice server already running"
    exit 0
fi
if [ ! -d "$BLUETTS_DIR/bluev3_onnx" ]; then
    echo "voice server NOT started: BlueTTS is not installed in $BLUETTS_DIR (see scripts/README.md)."
    echo "The robot will speak with its own voice."
    exit 0
fi
mkdir -p "$ENGINE_DIR/logs"
cd "$ENGINE_DIR" && nohup uv run --project "$BLUETTS_DIR" python scripts/voice_server.py \
    >> "$ENGINE_DIR/logs/voice_server.log" 2>&1 &
echo "voice server starting (ready in ~10 s; log: logs/voice_server.log)"
