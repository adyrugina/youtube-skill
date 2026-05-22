---
name: youtube
description: Process a YouTube URL into transcript and summary artifacts. Use when Ady shares a YouTube link or asks to transcribe/summarize a video. Handles download, transcription via parakeet-mlx, comment extraction, and summary generation with retry/fallback strategies.
---

# YouTube

## Overview

Use this skill to run a reliable, mostly non-interactive YouTube processing pipeline:
- Download metadata and audio with `yt-dlp` retry/fallback strategies
- Transcribe with `parakeet-mlx`
- Save transcript markdown to `~/Documents/Work/00-Inbox/You-Tube-transcripts/`
- Save comment snapshots for sentiment analysis when available
- Auto-clean temporary files without explicit `rm /tmp/*` commands

## Workflow

1. Run mechanical processing first.

```bash
python3 <skill-root>/scripts/process_video.py "<youtube_url>"
```

2. Parse JSON output:
- `transcript_path`: transcript markdown created successfully
- `comments_path`: JSON snapshot for sentiment analysis (nullable)
- `warnings`: non-fatal issues (`comments-fetch-failed`, `comments-unavailable`, etc.)
- `transcription_seconds`: actual transcription runtime

3. Generate summary markdown from transcript content:
- Save to `~/Documents/Work/00-Inbox/YYYY-MM-DD-{slug}-summary.md`
- Preserve existing summary frontmatter and section layout
- If `comments_path` is null, include:
  `*Comments were disabled or unavailable for this video.*`

4. Report only final operator outputs:
- Transcript path
- Summary path
- Duration and transcription time
- Any non-fatal warnings

## Reliability Rules

- Default to `--cookie-mode auto`:
  try non-cookie requests first, then cookie-based attempts only if needed.
- Treat comments as optional:
  continue processing when comment fetch fails.
- Avoid manual temp cleanup:
  keep default auto-cleanup behavior (`--keep-temp` only for debugging).
- Keep output format stable:
  transcript frontmatter fields and locations must match legacy behavior.

## Scripts

### `scripts/process_video.py`
Run end-to-end mechanical pipeline and emit machine-readable JSON.

Key flags:
- `--cookie-mode auto|always|never`
- `--verbose`
- `--keep-temp`
- `--json-out <path>`
- `--yt-dlp-bin`, `--parakeet-bin`, `--ffmpeg-bin`

### `scripts/render_transcript.py`
Render transcript markdown in legacy format when transcript text already exists.

## References

- Use `references/troubleshooting.md` for recovery steps when `yt-dlp`, comments, or transcription fails.
