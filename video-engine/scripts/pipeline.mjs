#!/usr/bin/env node
/**
 * End-to-end FirePro Adda video pipeline:
 *   Edge TTS -> FFmpeg mix/loudnorm -> Whisper (or Edge TTS) captions -> HyperFrames lint & render
 */

import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const PYTHON = path.join(ROOT, ".venv", "bin", "python");
const HYPERFRAMES = path.join(ROOT, "node_modules", ".bin", "hyperframes");

function parseArgs(argv) {
  const opts = {
    composition: path.join(ROOT, "compositions", "promo-vertical", "index.html"),
    voice: "en-IN-PrabhatNeural",
    rate: "+0%",
    pitch: "+0Hz",
    bgm: null,
    bgmVolume: "0.18",
    captionSource: "whisper",
    whisperModel: "base",
    language: null,
    out: path.join(ROOT, "out", "firepro-promo.mp4"),
    fps: "30",
    quality: "standard",
    keepWork: false,
    title: null,
    eyebrow: null,
    subtitle: null,
    badge: null,
    cta: null,
    ctaButton: null,
    script: null,
    scriptFile: null,
  };

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    const next = () => {
      if (i + 1 >= argv.length) throw new Error(`Missing value for ${arg}`);
      i += 1;
      return argv[i];
    };
    switch (arg) {
      case "--script": opts.script = next(); break;
      case "--script-file": opts.scriptFile = path.resolve(next()); break;
      case "--composition": opts.composition = path.resolve(next()); break;
      case "--voice": opts.voice = next(); break;
      case "--rate": opts.rate = next(); break;
      case "--pitch": opts.pitch = next(); break;
      case "--bgm": opts.bgm = path.resolve(next()); break;
      case "--bgm-volume": opts.bgmVolume = next(); break;
      case "--caption-source": opts.captionSource = next(); break;
      case "--whisper-model": opts.whisperModel = next(); break;
      case "--language": opts.language = next(); break;
      case "--out": opts.out = path.resolve(next()); break;
      case "--fps": opts.fps = next(); break;
      case "--quality": opts.quality = next(); break;
      case "--title": opts.title = next(); break;
      case "--eyebrow": opts.eyebrow = next(); break;
      case "--subtitle": opts.subtitle = next(); break;
      case "--badge": opts.badge = next(); break;
      case "--cta": opts.cta = next(); break;
      case "--cta-button": opts.ctaButton = next(); break;
      case "--keep-work": opts.keepWork = true; break;
      case "-h":
      case "--help":
        console.log(`Usage: node scripts/pipeline.mjs --script-file <txt> [options]

Options:
  --script <text>           Inline script text
  --script-file <path>      UTF-8 script text file
  --composition <path>      HyperFrames HTML template (default: compositions/promo-vertical/index.html)
  --voice <name>            Edge TTS voice (default: en-IN-PrabhatNeural)
  --rate <rate>             Edge TTS speech rate (default: +0%)
  --bgm <path>              Optional background music file (sidechain-ducked via FFmpeg)
  --bgm-volume <float>      BGM volume multiplier (default: 0.18)
  --caption-source <mode>   whisper | edge-tts (default: whisper)
  --whisper-model <size>    Whisper model for faster-whisper (default: base)
  --language <code>         Optional ISO language code (e.g. en, hi)
  --out <path>              Output MP4 path (default: out/firepro-promo.mp4)
  --fps <n>                 Render frame rate (default: 30)
  --quality <preset>        draft | standard | high (default: standard)
  --keep-work               Preserve intermediate work directory
`);
        process.exit(0);
      default:
        throw new Error(`Unknown option: ${arg}`);
    }
  }
  return opts;
}

function run(cmd, args, cwd = ROOT) {
  return execFileSync(cmd, args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "inherit"] });
}

function probeDuration(mediaPath) {
  const out = run("ffprobe", [
    "-v", "error",
    "-show_entries", "format=duration",
    "-of", "default=noprint_wrappers=1:nokey=1",
    mediaPath,
  ]).trim();
  const parsed = Number.parseFloat(out);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    throw new Error(`Could not determine duration for ${mediaPath} (got "${out}")`);
  }
  return parsed;
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (!fs.existsSync(PYTHON)) {
    throw new Error(`Python venv not found at ${PYTHON}. Run ./setup.sh first.`);
  }
  if (!fs.existsSync(HYPERFRAMES)) {
    throw new Error(`HyperFrames CLI not found at ${HYPERFRAMES}. Run ./setup.sh first.`);
  }
  if (!fs.existsSync(opts.composition)) {
    throw new Error(`Composition template not found: ${opts.composition}`);
  }
  if (!["whisper", "edge-tts"].includes(opts.captionSource)) {
    throw new Error(`Invalid --caption-source "${opts.captionSource}" (use whisper or edge-tts)`);
  }
  if (Boolean(opts.script) === Boolean(opts.scriptFile)) {
    throw new Error("Provide exactly one of --script or --script-file.");
  }

  fs.mkdirSync(path.dirname(opts.out), { recursive: true });
  const stem = path.basename(opts.out, path.extname(opts.out));
  const workDir = path.join(path.dirname(opts.out), `${stem}-work`);
  fs.rmSync(workDir, { recursive: true, force: true });
  fs.mkdirSync(workDir, { recursive: true });

  try {
    // 1. Synthesize narration with Edge TTS.
    const rawVoice = path.join(workDir, "voice.mp3");
    const ttsArgs = [
      path.join(ROOT, "scripts", "tts.py"),
      "--voice", opts.voice,
      "--rate", opts.rate,
      "--pitch", opts.pitch,
      "--out", rawVoice,
    ];
    if (opts.scriptFile) {
      ttsArgs.push("--text-file", opts.scriptFile);
    } else {
      ttsArgs.push("--text", opts.script);
    }
    run(PYTHON, ttsArgs);

    // 2. Normalize narration (and optionally sidechain-duck BGM) via FFmpeg.
    const mixedAudio = path.join(workDir, "narration.m4a");
    const mixArgs = ["--voice", rawVoice, "--out", mixedAudio];
    if (opts.bgm) {
      mixArgs.push("--bgm", opts.bgm, "--bgm-volume", opts.bgmVolume);
    }
    run(path.join(ROOT, "scripts", "mix_audio.sh"), mixArgs);

    const audioDuration = Number(probeDuration(mixedAudio).toFixed(3));
    const totalDuration = Number((audioDuration + 0.6).toFixed(3));

    // 3. Extract word-timed captions via faster-whisper or Edge TTS WordBoundary timings.
    let captionData;
    let srtSrc;
    let vttSrc;
    let jsonSrc;
    if (opts.captionSource === "whisper") {
      const whisperArgs = [
        path.join(ROOT, "scripts", "transcribe.py"),
        mixedAudio,
        "--out-dir", workDir,
        "--stem", "captions",
        "--model", opts.whisperModel,
        "--formats", "json,srt,vtt",
      ];
      if (opts.language) {
        whisperArgs.push("--language", opts.language);
      }
      run(PYTHON, whisperArgs);
      jsonSrc = path.join(workDir, "captions.json");
      srtSrc = path.join(workDir, "captions.srt");
      vttSrc = path.join(workDir, "captions.vtt");
      captionData = JSON.parse(fs.readFileSync(jsonSrc, "utf8"));
    } else {
      jsonSrc = path.join(workDir, "voice.timings.json");
      srtSrc = path.join(workDir, "voice.srt");
      vttSrc = path.join(workDir, "voice.vtt");
      captionData = JSON.parse(fs.readFileSync(jsonSrc, "utf8"));
    }

    // 4. Stage composition copy with injected audio, duration, and caption timings.
    const templateDir = path.dirname(opts.composition);
    fs.cpSync(templateDir, workDir, {
      recursive: true,
      filter: (src) => path.resolve(src) !== path.resolve(workDir),
    });
    const entryName = path.basename(opts.composition);
    const workHtmlPath = path.join(workDir, entryName);
    let html = fs.readFileSync(workHtmlPath, "utf8");

    const injectedData = {
      duration: totalDuration,
      words: captionData.words || [],
      ...(opts.eyebrow ? { eyebrow: opts.eyebrow } : {}),
      ...(opts.title ? { title: opts.title } : {}),
      ...(opts.subtitle ? { subtitle: opts.subtitle } : {}),
      ...(opts.badge ? { badge: opts.badge } : {}),
      ...(opts.cta ? { cta: opts.cta } : {}),
      ...(opts.ctaButton ? { ctaButton: opts.ctaButton } : {}),
    };

    const audioTag = `<audio id="narrationAudio" class="clip" src="narration.m4a" data-start="0" data-duration="${audioDuration}" data-track-index="5"></audio>`;
    html = html.replace("<!-- PIPELINE_AUDIO_SLOT -->", audioTag);
    html = html.replace(/data-duration="12"/g, `data-duration="${totalDuration}"`);
    const safeJson = JSON.stringify(injectedData).replace(/</g, "\\u003c");
    html = html.replace(
      "</head>",
      `  <script>window.__PIPELINE_DATA__ = ${safeJson};</script>\n  </head>`
    );
    fs.writeFileSync(workHtmlPath, html, "utf8");
    fs.copyFileSync(path.join(ROOT, "hyperframes.json"), path.join(workDir, "hyperframes.json"));

    // 5. Lint and render with HyperFrames.
    run(HYPERFRAMES, ["lint", workDir]);
    run(HYPERFRAMES, [
      "render",
      workDir,
      "-c", entryName,
      "--fps", opts.fps,
      "--quality", opts.quality,
      "--output", opts.out,
    ]);

    // 6. Export companion subtitles & transcript next to the rendered MP4.
    const outStem = path.join(path.dirname(opts.out), stem);
    fs.copyFileSync(jsonSrc, `${outStem}.captions.json`);
    fs.copyFileSync(srtSrc, `${outStem}.srt`);
    fs.copyFileSync(vttSrc, `${outStem}.vtt`);

    const sizeBytes = fs.statSync(opts.out).size;
    console.log(
      JSON.stringify(
        {
          output: opts.out,
          sizeBytes,
          duration: totalDuration,
          audioDuration,
          voice: opts.voice,
          captionSource: opts.captionSource,
          words: injectedData.words.length,
          subtitles: [`${outStem}.srt`, `${outStem}.vtt`, `${outStem}.captions.json`],
        },
        null,
        2
      )
    );
  } finally {
    if (!opts.keepWork) {
      fs.rmSync(workDir, { recursive: true, force: true });
    }
  }
}

main();
