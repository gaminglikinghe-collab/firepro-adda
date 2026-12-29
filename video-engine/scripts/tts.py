#!/usr/bin/env python3
"""Generate speech and word-level subtitle timings with Edge TTS."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import edge_tts

TICKS_PER_SECOND = 10_000_000.0
DEFAULT_VOICE = "en-IN-PrabhatNeural"


def format_timestamp(seconds: float, *, vtt: bool = False) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    sep = "." if vtt else ","
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{ms:03d}"


def build_cues_from_words(words: list[dict[str, Any]], max_words: int = 4) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    for i in range(0, len(words), max_words):
        chunk = words[i : i + max_words]
        cues.append(
            {
                "start": chunk[0]["start"],
                "end": chunk[-1]["end"],
                "text": " ".join(w["word"] for w in chunk),
            }
        )
    return cues


def build_srt(cues: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        lines.append(
            f"{idx}\n{format_timestamp(cue['start'])} --> {format_timestamp(cue['end'])}\n{cue['text']}\n"
        )
    return "\n".join(lines).strip() + "\n" if lines else ""


def build_vtt(cues: list[dict[str, Any]]) -> str:
    lines: list[str] = ["WEBVTT\n"]
    for cue in cues:
        lines.append(
            f"{format_timestamp(cue['start'], vtt=True)} --> {format_timestamp(cue['end'], vtt=True)}\n{cue['text']}\n"
        )
    return "\n".join(lines).strip() + "\n"


async def list_voices(locale_filter: str | None) -> int:
    voices = await edge_tts.list_voices()
    for voice in voices:
        locale = voice.get("Locale", "")
        if locale_filter and not locale.lower().startswith(locale_filter.lower()):
            continue
        print(f"{voice['ShortName']}\t{voice.get('Gender', '')}\t{locale}")
    return 0


async def synthesize(
    *,
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    volume: str,
    out_audio: Path,
    write_timings: bool,
) -> dict[str, Any]:
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(
        text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        volume=volume,
        boundary="WordBoundary",
    )

    words: list[dict[str, Any]] = []
    with out_audio.open("wb") as audio_file:
        async for chunk in communicate.stream():
            chunk_type = chunk.get("type")
            if chunk_type == "audio":
                audio_file.write(chunk["data"])
            elif chunk_type == "WordBoundary":
                start = round(chunk["offset"] / TICKS_PER_SECOND, 3)
                duration = round(chunk["duration"] / TICKS_PER_SECOND, 3)
                word_text = str(chunk.get("text", "")).strip()
                if word_text:
                    words.append(
                        {
                            "word": word_text,
                            "start": start,
                            "end": round(start + duration, 3),
                        }
                    )

    duration_sec = words[-1]["end"] if words else 0.0
    files: list[str] = [str(out_audio)]

    if write_timings:
        stem = out_audio.with_suffix("")
        cues = build_cues_from_words(words)
        json_path = stem.with_suffix(".timings.json")
        srt_path = stem.with_suffix(".srt")
        vtt_path = stem.with_suffix(".vtt")

        json_path.write_text(
            json.dumps(
                {
                    "voice": voice,
                    "rate": rate,
                    "pitch": pitch,
                    "text": text,
                    "duration": duration_sec,
                    "words": words,
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        srt_path.write_text(build_srt(cues), encoding="utf-8")
        vtt_path.write_text(build_vtt(cues), encoding="utf-8")
        files.extend([str(json_path), str(srt_path), str(vtt_path)])

    return {
        "voice": voice,
        "words": len(words),
        "estimated_duration": duration_sec,
        "files": files,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Synthesize voiceover audio with Edge TTS and export word timings."
    )
    parser.add_argument("--list-voices", action="store_true", help="List available Edge TTS voices.")
    parser.add_argument("--locale", default=None, help="Filter --list-voices by locale prefix (e.g. en-IN, hi-IN).")
    parser.add_argument("--text", default=None, help="Text string to synthesize.")
    parser.add_argument("--text-file", default=None, help="Path to a UTF-8 script text file.")
    parser.add_argument("--voice", default=DEFAULT_VOICE, help=f"Edge TTS voice short name (default: {DEFAULT_VOICE}).")
    parser.add_argument("--rate", default="+0%", help="Speech rate adjustment (e.g. +10%%, -5%%).")
    parser.add_argument("--pitch", default="+0Hz", help="Pitch adjustment (e.g. +2Hz, -2Hz).")
    parser.add_argument("--volume", default="+0%", help="Volume adjustment (e.g. +0%%).")
    parser.add_argument("--out", default=None, help="Output MP3 file path.")
    parser.add_argument("--no-timings", action="store_true", help="Skip writing .timings.json, .srt, and .vtt.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.list_voices:
        return asyncio.run(list_voices(args.locale))

    if not args.out:
        print("Error: --out is required when synthesizing audio.", file=sys.stderr)
        return 1

    if bool(args.text) == bool(args.text_file):
        print("Error: provide exactly one of --text or --text-file.", file=sys.stderr)
        return 1

    if args.text_file:
        text = Path(args.text_file).read_text(encoding="utf-8").strip()
    else:
        text = args.text.strip()

    if not text:
        print("Error: script text is empty.", file=sys.stderr)
        return 1

    result = asyncio.run(
        synthesize(
            text=text,
            voice=args.voice,
            rate=args.rate,
            pitch=args.pitch,
            volume=args.volume,
            out_audio=Path(args.out).resolve(),
            write_timings=not args.no_timings,
        )
    )
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
