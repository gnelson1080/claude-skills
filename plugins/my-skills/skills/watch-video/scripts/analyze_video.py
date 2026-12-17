#!/usr/bin/env python3
"""
analyze_video.py - turn a video file into things Claude can perceive.

Produces, in --out:
  frames/       evenly spaced JPEG frames, file names carry the timestamp
  sheets/       contact sheets (several frames per image, timestamp labels)
  transcript.txt  timestamped speech transcript (if the video has audio)
  report.json   machine-readable summary
  report.md     human-readable summary (also printed to stdout)

Speech-to-text uses sherpa-onnx + Whisper ONNX models downloaded from the
sherpa-onnx GitHub releases page (GitHub is reachable from the Claude.ai
sandbox; Hugging Face is not). Everything degrades gracefully: if audio
transcription fails, frames and sheets are still produced.

Usage:
  python3 analyze_video.py VIDEO [--out DIR] [--max-frames N] [--interval SEC]
                           [--start SEC] [--end SEC] [--model NAME]
                           [--lang CODE] [--no-audio]
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

CACHE = Path(os.environ.get("VIDEO_SKILL_CACHE", "/tmp/video-skill-cache"))
RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"
MODELS = {  # name -> archive stem; english-only models end in .en
    "tiny.en": "sherpa-onnx-whisper-tiny.en",
    "base.en": "sherpa-onnx-whisper-base.en",
    "small.en": "sherpa-onnx-whisper-small.en",
    "tiny": "sherpa-onnx-whisper-tiny",
    "base": "sherpa-onnx-whisper-base",
    "small": "sherpa-onnx-whisper-small",
}
SR = 16000


def log(msg):
    print(f"[analyze_video] {msg}", file=sys.stderr, flush=True)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def fmt_ts(sec):
    sec = max(0.0, sec)
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:04.1f}" if s % 1 else f"{int(m)}:{int(s):02d}"


def probe(path):
    r = run(["ffprobe", "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(path)])
    if r.returncode != 0:
        sys.exit(f"ffprobe could not read {path}: {r.stderr.strip()}")
    info = json.loads(r.stdout)
    v = next((s for s in info["streams"] if s.get("codec_type") == "video"), None)
    a = next((s for s in info["streams"] if s.get("codec_type") == "audio"), None)
    if v is None:
        sys.exit("No video stream found in this file (audio-only or not a video).")
    dur = float(info["format"].get("duration") or v.get("duration") or 0)
    w, h = int(v.get("width", 0)), int(v.get("height", 0))
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(sd["rotation"])
    if abs(rot) in (90, 270):
        w, h = h, w
    fps = v.get("avg_frame_rate", "0/1")
    try:
        n, d = fps.split("/")
        fps = round(float(n) / float(d), 2) if float(d) else 0
    except Exception:
        fps = 0
    return {"duration": dur, "width": w, "height": h, "fps": fps,
            "has_audio": a is not None, "video_codec": v.get("codec_name"),
            "size_mb": round(os.path.getsize(path) / 1e6, 2)}


# ---------------------------------------------------------------- frames ----
def extract_frames(path, out, start, end, max_frames, interval):
    span = max(0.1, end - start)
    if interval is None:
        interval = max(0.5, span / max_frames)
    n = min(max_frames, max(1, math.ceil(span / interval)))
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for i in range(n):
        t = start + i * interval + (0.3 if i == 0 and start == 0 else 0)
        t = min(t, max(start, end - 0.05))
        name = f"frame_{i:03d}_{int(t // 60):02d}m{t % 60:04.1f}s.jpg"
        dst = frames_dir / name
        r = run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(path),
                 "-frames:v", "1", "-vf", "scale='min(720,iw)':-2", "-q:v", "3",
                 str(dst)])
        if r.returncode == 0 and dst.exists() and dst.stat().st_size > 0:
            frames.append({"t": round(t, 2), "ts": fmt_ts(t), "file": str(dst)})
    return frames, interval


def make_sheets(frames, out, portrait):
    from PIL import Image, ImageDraw, ImageFont
    sheets_dir = out / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    cols, rows, tile_w = (3, 2, 400) if portrait else (2, 3, 600)
    per = cols * rows
    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
    label_h, pad = 40, 8
    sheets = []
    for si in range(0, len(frames), per):
        chunk = frames[si:si + per]
        imgs = []
        for f in chunk:
            im = Image.open(f["file"]).convert("RGB")
            im = im.resize((tile_w, round(im.height * tile_w / im.width)))
            imgs.append(im)
        tile_h = max(im.height for im in imgs)
        W = cols * tile_w + (cols + 1) * pad
        H = rows * (tile_h + label_h) + (rows + 1) * pad
        sheet = Image.new("RGB", (W, H), (20, 20, 20))
        d = ImageDraw.Draw(sheet)
        for k, (f, im) in enumerate(zip(chunk, imgs)):
            r_, c_ = divmod(k, cols)
            x = pad + c_ * (tile_w + pad)
            y = pad + r_ * (tile_h + label_h + pad)
            d.rectangle([x, y, x + tile_w, y + label_h], fill=(255, 214, 0))
            d.text((x + 10, y + 6), f"#{si + k}  {f['ts']}", fill=(0, 0, 0), font=font)
            sheet.paste(im, (x, y + label_h))
        dst = sheets_dir / f"sheet_{si // per + 1:02d}_{chunk[0]['ts'].replace(':', 'm')}-{chunk[-1]['ts'].replace(':', 'm')}.jpg"
        sheet.save(dst, quality=88)
        sheets.append({"file": str(dst), "from": chunk[0]["ts"], "to": chunk[-1]["ts"],
                       "frames": [si + k for k in range(len(chunk))]})
    return sheets


# ------------------------------------------------------------ transcript ----
def download(url, dst):
    tmp = dst.with_suffix(dst.suffix + ".part")
    log(f"downloading {url.rsplit('/', 1)[-1]} ...")
    t0 = time.time()
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    tmp.rename(dst)
    log(f"  done in {time.time() - t0:.0f}s ({dst.stat().st_size / 1e6:.0f} MB)")


def ensure_sherpa():
    try:
        import sherpa_onnx  # noqa: F401
        return
    except ImportError:
        pass
    log("installing sherpa-onnx (pip) ...")
    r = run([sys.executable, "-m", "pip", "install", "-q", "sherpa-onnx",
             "--break-system-packages"])
    if r.returncode != 0:
        raise RuntimeError("pip install sherpa-onnx failed: " + r.stderr[-400:])


def ensure_model(name):
    stem = MODELS[name]
    mdir = CACHE / stem
    short = name  # file prefix inside archive, e.g. "tiny.en"
    enc = mdir / f"{short}-encoder.int8.onnx"
    if not enc.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        arc = CACHE / f"{stem}.tar.bz2"
        if not arc.exists():
            download(f"{RELEASE}/{stem}.tar.bz2", arc)
        log("unpacking model ...")
        with tarfile.open(arc) as t:
            t.extractall(CACHE)
        arc.unlink(missing_ok=True)
    vad = CACHE / "silero_vad.onnx"
    if not vad.exists():
        download(f"{RELEASE}/silero_vad.onnx", vad)
    return {"encoder": str(enc), "decoder": str(mdir / f"{short}-decoder.int8.onnx"),
            "tokens": str(mdir / f"{short}-tokens.txt"), "vad": str(vad)}


def load_audio(path, start, end):
    import numpy as np
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
           "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg audio decode failed: " + r.stderr.decode()[-300:])
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def speech_segments(samples, vad_path):
    import sherpa_onnx
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = vad_path
    cfg.silero_vad.min_silence_duration = 0.4
    cfg.silero_vad.min_speech_duration = 0.25
    cfg.silero_vad.max_speech_duration = 25
    cfg.sample_rate = SR
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=60)
    ws = cfg.silero_vad.window_size
    segs = []

    def drain():
        while not vad.empty():
            s = vad.front
            segs.append((s.start / SR, list(s.samples)))
            vad.pop()

    for i in range(0, len(samples), ws):
        vad.accept_waveform(samples[i:i + ws])
        drain()
    vad.flush()
    drain()
    return segs


def transcribe(path, start, end, model, lang):
    import numpy as np
    import sherpa_onnx
    m = ensure_model(model)
    samples = load_audio(path, start, end)
    if len(samples) < SR * 0.3:
        return [], "audio too short"
    peak = float(np.abs(samples).max()) if len(samples) else 0.0
    if peak < 1e-3:
        return [], "audio track is silent"
    rec = sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=m["encoder"], decoder=m["decoder"], tokens=m["tokens"],
        language=("" if lang == "auto" else lang) if not model.endswith(".en") else "en",
        task="transcribe", num_threads=max(1, min(4, os.cpu_count() or 1)))
    try:
        segs = speech_segments(samples, m["vad"])
    except Exception as e:  # VAD failed: fall back to fixed 25 s chunks
        log(f"VAD failed ({e}); using fixed chunks")
        step = SR * 25
        segs = [(i / SR, samples[i:i + step]) for i in range(0, len(samples), step)]
    lines = []
    for seg_start, seg in segs:
        st = rec.create_stream()
        st.accept_waveform(SR, np.asarray(seg, dtype=np.float32))
        rec.decode_stream(st)
        text = st.result.text.strip()
        if text:
            t0 = start + seg_start
            t1 = t0 + len(seg) / SR
            lines.append({"start": round(t0, 2), "end": round(t1, 2),
                          "ts": f"{fmt_ts(t0)}-{fmt_ts(t1)}", "text": text})
    note = None if lines else "no speech detected (music-only or silent?)"
    return lines, note


# ------------------------------------------------------------------ main ----
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", default=None, help="output dir (default /home/claude/video_<name>)")
    ap.add_argument("--max-frames", type=int, default=30)
    ap.add_argument("--interval", type=float, default=None,
                    help="seconds between frames (default: spread --max-frames evenly)")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--model", default="auto", choices=["auto"] + sorted(MODELS),
                    help="auto = base for clips <=2 min, tiny for longer (sandbox has 1 CPU)")
    ap.add_argument("--lang", default="en",
                    help="'en' (default), a language code like 'es', or 'auto' to detect")
    ap.add_argument("--no-audio", action="store_true", help="skip transcription")
    args = ap.parse_args()

    src = Path(args.video)
    if not src.exists():
        sys.exit(f"File not found: {src}")
    out = Path(args.out or f"/home/claude/video_{src.stem[:40].replace(' ', '_')}")
    out.mkdir(parents=True, exist_ok=True)

    info = probe(src)
    end = min(args.end, info["duration"]) if args.end else info["duration"]
    start = max(0.0, min(args.start, end))
    portrait = info["height"] > info["width"]
    log(f"{info['duration']:.1f}s, {info['width']}x{info['height']}, audio={info['has_audio']}")

    frames, interval = extract_frames(src, out, start, end, args.max_frames, args.interval)
    sheets = make_sheets(frames, out, portrait) if frames else []
    log(f"{len(frames)} frames every {interval:.2f}s, {len(sheets)} contact sheets")

    if args.model == "auto":
        size = "base" if (end - start) <= 120 else "tiny"
        args.model = f"{size}.en" if args.lang == "en" else size
    elif args.lang != "en" and args.model.endswith(".en"):
        args.model = args.model[:-3]  # english-only model can't do other languages
    log(f"speech model: whisper {args.model}" + ("" if args.model.endswith(".en") else f", lang={args.lang}"))

    transcript, audio_note = [], None
    if args.no_audio:
        audio_note = "skipped (--no-audio)"
    elif not info["has_audio"]:
        audio_note = "video has no audio track"
    else:
        try:
            ensure_sherpa()
            t0 = time.time()
            transcript, audio_note = transcribe(src, start, end, args.model, args.lang)
            log(f"transcribed in {time.time() - t0:.0f}s ({len(transcript)} segments)")
        except Exception as e:
            audio_note = f"transcription unavailable: {e}"
            log(audio_note)

    (out / "transcript.txt").write_text(
        "\n".join(f"[{l['ts']}] {l['text']}" for l in transcript) or f"({audio_note})")
    report = {"video": str(src), "range": [round(start, 2), round(end, 2)], **info,
              "frame_interval_s": round(interval, 2), "frames": frames, "sheets": sheets,
              "transcript": transcript, "audio_note": audio_note,
              "asr_model": None if args.no_audio else args.model}
    (out / "report.json").write_text(json.dumps(report, indent=2))

    md = [f"# Video report: {src.name}",
          f"- Length: {fmt_ts(info['duration'])}  | analyzed {fmt_ts(start)}-{fmt_ts(end)}",
          f"- Size: {info['width']}x{info['height']} ({'portrait' if portrait else 'landscape'}), "
          f"{info['fps']} fps, {info['size_mb']} MB",
          f"- Frames: {len(frames)} (one every {interval:.2f}s) in {out / 'frames'}",
          "", "## Contact sheets (view these first, in order)"]
    md += [f"- {s['file']}  ({s['from']} to {s['to']})" for s in sheets]
    md += ["", f"## Transcript (Whisper {args.model}; rough, check odd words)"]
    md += [f"[{l['ts']}] {l['text']}" for l in transcript] or [f"({audio_note})"]
    if transcript and audio_note:
        md.append(f"(note: {audio_note})")
    text = "\n".join(md)
    (out / "report.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
