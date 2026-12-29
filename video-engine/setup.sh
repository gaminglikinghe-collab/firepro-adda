#!/usr/bin/env bash
set -euo pipefail

# Idempotent setup for FirePro Adda's video engine:
#   - FFmpeg & FFprobe (system package)
#   - HyperFrames CLI + bundled headless Chrome (Node.js)
#   - Edge TTS & faster-whisper (isolated Python virtualenv)

VIDEO_ENGINE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> [1/4] Checking FFmpeg & FFprobe"
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg
  else
    echo "Error: ffmpeg/ffprobe not found and apt-get is unavailable. Please install FFmpeg manually." >&2
    exit 1
  fi
fi
ffmpeg -version | head -n 1
ffprobe -version | head -n 1

echo "==> [2/4] Installing HyperFrames Node dependencies"
if ! command -v node >/dev/null 2>&1; then
  echo "Error: Node.js >= 22.19 is required." >&2
  exit 1
fi
if [[ -f "$VIDEO_ENGINE_DIR/package-lock.json" ]]; then
  env -C "$VIDEO_ENGINE_DIR" npm ci --no-audit --no-fund
else
  env -C "$VIDEO_ENGINE_DIR" npm install --no-audit --no-fund
fi

echo "==> [3/4] Ensuring HyperFrames headless Chrome"
env -C "$VIDEO_ENGINE_DIR" npx hyperframes browser ensure

echo "==> [4/4] Setting up Python virtualenv (edge-tts + faster-whisper)"
if [[ ! -x "$VIDEO_ENGINE_DIR/.venv/bin/python" ]]; then
  python3 -m venv "$VIDEO_ENGINE_DIR/.venv"
fi
"$VIDEO_ENGINE_DIR/.venv/bin/pip" install -q -r "$VIDEO_ENGINE_DIR/requirements.txt"

chmod +x "$VIDEO_ENGINE_DIR/scripts/mix_audio.sh" "$VIDEO_ENGINE_DIR/setup.sh"

echo "==> Verifying installed stack"
env -C "$VIDEO_ENGINE_DIR" npx hyperframes --version
"$VIDEO_ENGINE_DIR/.venv/bin/python" -c "import edge_tts, faster_whisper; print('edge-tts', edge_tts.__version__ if hasattr(edge_tts, '__version__') else 'ok'); print('faster-whisper', faster_whisper.__version__)"
echo "==> FirePro Adda video engine is ready."
