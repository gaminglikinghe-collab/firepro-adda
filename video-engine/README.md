# FirePro Adda Video Engine

Programmatic video generation toolkit for FirePro Adda using:

- **HyperFrames** (`hyperframes` CLI + bundled headless Chrome) — HTML/CSS/GSAP compositions rendered deterministically to MP4
- **FFmpeg / FFprobe** — audio normalization (`loudnorm`), optional sidechain-ducked background music, and media probing
- **faster-whisper** — local CPU-friendly Whisper transcription (`int8`) emitting word-timed JSON, SRT, and VTT captions
- **Edge TTS** (`edge-tts`) — neural text-to-speech voiceovers with `WordBoundary` timing exports

## Directory Layout

```text
video-engine/
  assets/scripts/sunday-cup-promo.txt   # Sample FirePro Adda promo voiceover script
  compositions/promo-vertical/          # 9:16 (1080×1920) Season 04 promo template
  scripts/
    tts.py                              # Edge TTS synthesis + word-timed JSON/SRT/VTT
    transcribe.py                       # faster-whisper transcription + JSON/SRT/VTT
    mix_audio.sh                        # FFmpeg loudnorm & optional BGM sidechain ducking
    pipeline.mjs                        # End-to-end TTS -> FFmpeg -> Whisper -> HyperFrames
  hyperframes.json                      # HyperFrames project config
  package.json                          # CLI scripts & pinned hyperframes dependency
  requirements.txt                      # edge-tts & faster-whisper
  setup.sh                              # Idempotent environment installer
```

## Quick Start

From `video-engine/`:

```bash
# 1. Install/verify all dependencies (idempotent)
./setup.sh

# 2. Check environment health
npm run doctor

# 3. Lint the vertical promo template
npm run lint

# 4. Run the full end-to-end sample pipeline (Edge TTS -> FFmpeg -> Whisper -> MP4)
npm run pipeline:sample
```

Outputs are written to `out/sunday-cup-promo.mp4` along with `.srt`, `.vtt`, and `.captions.json`.

## Common Commands

### Full pipeline (script -> video + captions)

```bash
node scripts/pipeline.mjs \
  --script-file assets/scripts/sunday-cup-promo.txt \
  --voice en-IN-PrabhatNeural \
  --caption-source whisper \
  --whisper-model base \
  --out out/sunday-cup-promo.mp4
```

Optional flags:

- `--script "<text>"` — pass inline text instead of `--script-file`
- `--bgm <music.mp3> --bgm-volume 0.18` — mix and sidechain-duck background music under narration
- `--caption-source edge-tts` — use Edge TTS `WordBoundary` timings directly (skips Whisper model download)
- `--title`, `--eyebrow`, `--subtitle`, `--badge`, `--cta`, `--cta-button` — override template copy
- `--language en` (or `hi`, etc.) — hint language for Whisper
- `--fps 30 --quality standard` — adjust render settings (`draft`, `standard`, `high`)
- `--keep-work` — retain intermediate audio, transcript, and staged HTML files

### Voiceover only (Edge TTS)

```bash
# List Indian English and Hindi voices
.venv/bin/python scripts/tts.py --list-voices --locale en-IN
.venv/bin/python scripts/tts.py --list-voices --locale hi-IN

# Generate narration + SRT/VTT/word timings
.venv/bin/python scripts/tts.py \
  --script-file assets/scripts/sunday-cup-promo.txt \
  --voice en-IN-PrabhatNeural \
  --out out/voice.mp3
```

Popular regional voices: `en-IN-PrabhatNeural`, `en-IN-NeerjaNeural`, `hi-IN-MadhurNeural`, `hi-IN-SwaraNeural`.

### Transcription only (faster-whisper)

```bash
.venv/bin/python scripts/transcribe.py out/voice.mp3 \
  --model base \
  --out-dir out \
  --stem transcript \
  --formats json,srt,vtt
```

On CPU-only machines, `tiny` and `base` run quickly with `--compute-type int8`; use `small` or `medium` when higher accuracy is needed.

### Audio mixing only (FFmpeg)

```bash
./scripts/mix_audio.sh --voice out/voice.mp3 --bgm bgm.mp3 --bgm-volume 0.18 --out out/mixed.m4a
```

### Live preview / manual HyperFrames render

```bash
npm run preview
npm run render:promo
```

## Repeatability

The repository includes [`.agents/environment.json`](../.agents/environment.json), which runs `bash video-engine/setup.sh` automatically in new remote conversation environments and collaborator devcontainers.
