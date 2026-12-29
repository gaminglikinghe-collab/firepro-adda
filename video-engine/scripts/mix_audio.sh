#!/usr/bin/env bash
set -euo pipefail

# Mix narration with optional background music (sidechain-ducked + loudnorm) via FFmpeg.
# Usage:
#   ./scripts/mix_audio.sh --voice voice.mp3 [--bgm music.mp3] [--bgm-volume 0.18] --out mixed.m4a

VOICE=""
BGM=""
BGM_VOLUME="0.18"
OUT=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --voice)
      VOICE="${2:-}"
      shift 2
      ;;
    --bgm)
      BGM="${2:-}"
      shift 2
      ;;
    --bgm-volume)
      BGM_VOLUME="${2:-}"
      shift 2
      ;;
    --out)
      OUT="${2:-}"
      shift 2
      ;;
    -h|--help)
      sed -n '3,6p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

if [[ -z "$VOICE" || -z "$OUT" ]]; then
  echo "Error: --voice and --out are required." >&2
  exit 1
fi

if [[ ! -f "$VOICE" ]]; then
  echo "Error: voice file not found: $VOICE" >&2
  exit 1
fi

mkdir -p "$(dirname "$OUT")"

if [[ -z "$BGM" ]]; then
  ffmpeg -y -i "$VOICE" \
    -af "loudnorm=I=-16:TP=-1.5:LRA=11" \
    -ar 48000 -ac 2 \
    "$OUT"
else
  if [[ ! -f "$BGM" ]]; then
    echo "Error: bgm file not found: $BGM" >&2
    exit 1
  fi
  VOICE_DUR="$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$VOICE")"
  FADE_START="$(awk -v d="$VOICE_DUR" 'BEGIN { s = d - 1.2; print (s > 0 ? s : 0) }')"
  ffmpeg -y -i "$VOICE" -stream_loop -1 -i "$BGM" \
    -filter_complex "\
      [0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[v_sc][v_mix]; \
      [1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:${VOICE_DUR},asetpts=PTS-STARTPTS,volume=${BGM_VOLUME},afade=t=out:st=${FADE_START}:d=1.2[m_raw]; \
      [m_raw][v_sc]sidechaincompress=threshold=0.03:ratio=6:attack=25:release=250[m_duck]; \
      [v_mix][m_duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]" \
    -map "[aout]" -ar 48000 -ac 2 \
    "$OUT"
fi
