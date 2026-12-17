---
name: watch-video
description: Watch a video file the user uploads, such as an Instagram reel, TikTok, YouTube download, screen recording, or phone clip (.mp4, .mov, .webm, .m4v, .mkv). It pulls timestamped frames and contact sheets so Claude can see the video, and transcribes the speech so Claude can hear it. Use this skill whenever the user uploads or attaches a video, or asks Claude to watch, review, summarize, explain, or fact-check a video, reel, or clip, or asks what someone says or does in one, even if they never mention a skill. Also use it when the user pastes an Instagram, TikTok, or YouTube link, so Claude can explain that links can't be opened and tell them how to send the file.
---

# Watch Video

Claude can't play video or audio directly. This skill converts a video file into the two things Claude *can* take in: still images (frames and contact sheets with timestamps) and text (a timestamped speech transcript). Claude then answers the user from those.

## When the user sends a link instead of a file

Instagram, TikTok, and most social links can't be opened from the sandbox. The sites need a login, and the sandbox network blocks them. Don't try to fetch the link. Tell the user in one or two sentences how to get the file to you:

- **Instagram:** save the reel if the download option shows, or screen-record it (iPhone: Control Center → Screen Recording; Android: Quick Settings → Screen record), then attach the video here.
- **Other apps:** same approach, save or screen-record, then attach.

## Workflow

### 1. Find the video
List `/mnt/user-data/uploads/` and pick the video file(s). If there are several, process the one the user is asking about, or all of them if that's unclear.

### 2. Run the analyzer
```bash
python3 /path/to/this/skill/scripts/analyze_video.py "/mnt/user-data/uploads/<file>" --out /home/claude/video_<short-name>
```
Use the real path of this skill folder. The script prints a report listing the contact sheets and the transcript.

Timing (the sandbox has 1 CPU): frames take a few seconds. Speech takes roughly half the clip length, and up to 1.5× the clip length on the first run of a session, which also downloads and loads the speech model. Clips over 2 minutes switch to a faster model automatically. For a long video where the user only cares about the visuals, add `--no-audio`.

### 3. Look at the video
View the contact sheets in order with the `view` tool. Each tile has a yellow label with frame number and timestamp. Sheets give you the story of the video cheaply.

Then zoom in where it matters. Open individual files in `frames/` when on-screen text is small, when a specific moment matters (a product label, a number, a face, a step in a tutorial), or when two sheets disagree.

When the user asks about a specific moment ("what's on screen at 0:12?"), re-run on just that window with dense frames:
```bash
python3 .../analyze_video.py VIDEO --out /home/claude/video_zoom --start 10 --end 15 --interval 0.25 --no-audio
```

### 4. Read the transcript
`transcript.txt` has lines like `[0:03.1-0:07.9] text`. Treat it as a rough draft:
- Whisper mishears names, brand names, slang, and numbers. When a word matters and looks odd, say it's unclear rather than guessing.
- Over music or silence, Whisper sometimes invents short phrases ("Thank you.", "you"). If a line doesn't fit what the frames show, discount it.
- Burned-in captions in the frames are usually more accurate than the transcript. When they disagree, trust the frames.
- "no speech detected" usually means a music-only reel or a voiceover buried under music.

**Music:** if the transcript is mostly lyrics from a song playing in the video, don't reproduce the lyrics in your answer. Say there's a song playing, and describe its mood, or name it if the user or the video names it. Song lyrics are copyrighted. Spoken content (someone talking to the camera, a voiceover, an interview) is fine to quote and summarize.

### 5. Answer the user
Answer what they actually asked: a summary, the recipe steps, what the person claims, whether it's real, the product name, and so on. Cite timestamps like "at 0:12" so they can check. Don't narrate the pipeline (frames, sheets, models). Just answer as if you watched it.

For fact-check requests, separate what the video shows from what it claims, and say which claims you can verify.

## Options

| Flag | Default | Use for |
|---|---|---|
| `--max-frames N` | 30 | More frames for long or fast-cut videos (cost: more images to view) |
| `--interval S` | auto | Fixed spacing, such as `0.25` for a zoom-in |
| `--start S --end S` | whole video | Focus on one section |
| `--lang CODE` | `en` | Non-English speech: `es`, `fr`, ..., or `auto` to detect |
| `--model NAME` | auto | `tiny.en`/`base.en`/`small.en` or multilingual `tiny`/`base`/`small`; bigger is slower but more accurate |
| `--no-audio` | off | Skip transcription |

## Troubleshooting
- **Model download fails (network blocked):** frames still work. Tell the user the audio couldn't be transcribed this time and answer from the visuals and any on-screen captions.
- **Spanish or other languages come out as garbled English:** re-run with `--lang es` (or `--lang auto`).
- **`ffprobe could not read`:** the upload may be incomplete or an unusual format. Ask the user to re-send it or screen-record it again.
- **Very long video (over 10 minutes):** ask what part they care about, or run `--no-audio` first for an overview, then transcribe only the relevant window with `--start/--end`.
