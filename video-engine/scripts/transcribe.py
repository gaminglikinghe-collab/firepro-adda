#!/usr/bin/env python3
"""Transcribe audio or video files with faster-whisper into JSON, SRT, and VTT."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any


def format_timestamp(seconds: float, *, vtt: bool = False) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    sep = "." if vtt else ","
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{ms:03d}"


def build_srt(segments: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for idx, seg in enumerate(segments, start=1):
        start = format_timestamp(seg["start"], vtt=False)
        end = format_timestamp(seg["end"], vtt=False)
        lines.append(f"{idx}\n{start} --> {end}\n{seg['text'].strip()}\n")
    return "\n".join(lines).strip() + "\n" if lines else ""


def build_vtt(segments: list[dict[str, Any]]) -> str:
    lines: list[str] = ["WEBVTT\n"]
    for seg in segments:
        start = format_timestamp(seg["start"], vtt=True)
        end = format_timestamp(seg["end"], vtt=True)
        lines.append(f"{start} --> {end}\n{seg['text'].strip()}\n")
    return "\n".join(lines).strip() + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Transcribe media with faster-whisper and emit word-timed JSON, SRT, and VTT."
    )
    parser.add_argument("input", help="Path to input audio or video file.")
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Directory for output files (defaults to input file's directory).",
    )
    parser.add_argument(
        "--stem",
        default=None,
        help="Output filename stem without extension (defaults to input stem).",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("WHISPER_MODEL", "base"),
        help="Whisper model size/name (tiny, base, small, medium, large-v3, etc.).",
    )
    parser.add_argument(
        "--language",
        default=None,
        help="Optional ISO language code (e.g. en, hi). Auto-detected if omitted.",
    )
    parser.add_argument(
        "--device",
        default="cpu",
        help="Inference device (cpu, cuda, auto).",
    )
    parser.add_argument(
        "--compute-type",
        default="int8",
        help="CTranslate2 compute type (int8 recommended on CPU, float16 on GPU).",
    )
    parser.add_argument(
        "--formats",
        default="json,srt,vtt",
        help="Comma-separated output formats to write (json,srt,vtt).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir).resolve() if args.out_dir else input_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.stem or input_path.stem
    formats = {fmt.strip().lower() for fmt in args.formats.split(",") if fmt.strip()}

    from faster_whisper import WhisperModel

    model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type)
    raw_segments, info = model.transcribe(
        str(input_path),
        language=args.language,
        word_timestamps=True,
        vad_filter=True,
    )

    segments: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []
    full_text_parts: list[str] = []

    for seg in raw_segments:
        seg_words: list[dict[str, Any]] = []
        for w in seg.words or []:
            word_entry = {
                "word": w.word.strip(),
                "start": round(float(w.start), 3),
                "end": round(float(w.end), 3),
                "probability": round(float(w.probability), 4),
            }
            if word_entry["word"]:
                seg_words.append(word_entry)
                words.append(word_entry)
        text = seg.text.strip()
        if text:
            full_text_parts.append(text)
        segments.append(
            {
                "id": seg.id,
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": text,
                "words": seg_words,
            }
        )

    payload = {
        "source": str(input_path),
        "model": args.model,
        "language": info.language,
        "language_probability": round(float(info.language_probability), 4),
        "duration": round(float(info.duration), 3),
        "text": " ".join(full_text_parts).strip(),
        "segments": segments,
        "words": words,
    }

    written: list[str] = []
    if "json" in formats:
        json_path = out_dir / f"{stem}.json"
        json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(str(json_path))
    if "srt" in formats:
        srt_path = out_dir / f"{stem}.srt"
        srt_path.write_text(build_srt(segments), encoding="utf-8")
        written.append(str(srt_path))
    if "vtt" in formats:
        vtt_path = out_dir / f"{stem}.vtt"
        vtt_path.write_text(build_vtt(segments), encoding="utf-8")
        written.append(str(vtt_path))

    print(
        json.dumps(
            {
                "language": payload["language"],
                "duration": payload["duration"],
                "segments": len(segments),
                "words": len(words),
                "files": written,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
