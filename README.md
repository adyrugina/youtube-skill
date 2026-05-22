# youtube-skill

A [Claude Code](https://claude.com/claude-code) skill that turns a YouTube URL into a clean transcript plus a summary you can read later — fully offline, with retry/fallback logic that handles the YouTube nonsense for you.

Drop a link into Claude — *"summarise this video: https://youtu.be/..."* — and Claude downloads the audio, transcribes it locally with [`parakeet-mlx`](https://github.com/anthropic-experimental/parakeet-mlx) (Apple Silicon), pulls top comments where possible, writes a transcript markdown, and then generates a summary markdown alongside it.

> Built for macOS / Apple Silicon. The transcription step uses `parakeet-mlx`, which runs on MLX. The download step is portable, but the on-device transcription is not.

---

## Why this skill exists

Most "YouTube to summary" workflows are flaky: `yt-dlp` gets blocked, cookie modes drift, comments fail, transcription tools crash on silent setup errors. Each failure mode silently breaks the pipeline.

This skill wraps the messy parts behind a single Python entry point that:

- **Retries every download step** with cookie-mode fallbacks (`auto` → tries non-cookie first, then your installed browsers, in order).
- **Treats comments as optional** — if they're disabled or fetch fails, the transcript still ships and a `comments-fetch-failed` warning gets returned.
- **Auto-cleans temp files** via `tempfile.TemporaryDirectory` so you don't accumulate gigabytes of stale `.wav` and `.webm`.
- **Returns structured JSON** with `transcript_path`, `comments_path`, `warnings`, and `transcription_seconds` — so Claude knows exactly what happened and can write a sensible follow-up summary.

You get reliable output without thinking about cookie modes, retries, or temp cleanup.

---

## Installation

### 1. Install runtime dependencies

You need three CLI tools on your `PATH`:

```bash
brew install yt-dlp ffmpeg
pipx install parakeet-mlx     # or: pip3 install parakeet-mlx
```

- [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) — downloads YouTube metadata, audio, and comments.
- [`ffmpeg`](https://ffmpeg.org/) — audio conversion (script targets 16kHz mono WAV).
- [`parakeet-mlx`](https://github.com/anthropic-experimental/parakeet-mlx) — on-device transcription. Apple Silicon only.

Verify each is reachable:
```bash
which yt-dlp ffmpeg parakeet-mlx
```

### 2. Install the skill

```bash
git clone https://github.com/adyrugina/youtube-skill.git
mkdir -p ~/.claude/skills/youtube
cp -R youtube-skill/SKILL.md youtube-skill/scripts youtube-skill/references ~/.claude/skills/youtube/
```

### 3. Try it

In Claude Code:
- *"summarise this YouTube video: https://youtu.be/dQw4w9WgXcQ"*
- *"transcribe this: <url>"*

Claude runs `process_video.py`, parses the JSON, and writes a summary markdown next to the transcript.

Or run the pipeline directly:
```bash
python3 ~/.claude/skills/youtube/scripts/process_video.py "https://youtu.be/dQw4w9WgXcQ"
```

---

## Output

By default the script writes to `~/Documents/Work/00-Inbox/`:

```
~/Documents/Work/00-Inbox/
├── You-Tube-transcripts/
│   └── YYYY-MM-DD-<slug>-transcript.md
└── YYYY-MM-DD-<slug>-comments.json   ← only if comments were fetched
```

The summary markdown (written by Claude after parsing the JSON from `process_video.py`) lands at:
```
~/Documents/Work/00-Inbox/YYYY-MM-DD-<slug>-summary.md
```

To change the output directory:
```bash
python3 scripts/process_video.py "<url>" --output-root /path/to/your/inbox
```

---

## Key CLI flags

```
--output-root <dir>          Default: ~/Documents/Work/00-Inbox
--cookie-mode auto|always|never  Default: auto (try no-cookie first, then browsers)
--cookie-browsers safari,chrome,brave,edge,firefox   (default order; macOS app paths)
--timeout-seconds <int>      Per-attempt timeout
--keep-temp                  Skip auto-cleanup (debugging only)
--verbose                    Stream subprocess output
--json-out <path>            Write the JSON result to a file instead of stdout
--yt-dlp-bin / --parakeet-bin / --ffmpeg-bin   Override binary paths
```

Cookie mode `auto` tries `yt-dlp` without cookies first, then falls back to each installed browser in `--cookie-browsers` order. If none of the browser apps exist at standard macOS paths (`/Applications/Safari.app`, etc.), only the no-cookie attempt runs.

---

## JSON output contract

`process_video.py` always emits a JSON object — either to stdout or to `--json-out`:

```json
{
  "status": "ok",
  "transcript_path": "/Users/.../00-Inbox/You-Tube-transcripts/2026-05-22-some-video-transcript.md",
  "comments_path": "/Users/.../00-Inbox/2026-05-22-some-video-comments.json",
  "warnings": ["comments-fetch-failed"],
  "transcription_seconds": 42.7
}
```

`comments_path` is `null` when comments were unavailable. `warnings` is an array — known values include `comments-fetch-failed`, `comments-unavailable`. Claude's `SKILL.md` instructs it to surface warnings to you and add a `*Comments were disabled or unavailable for this video.*` line to the summary when relevant.

---

## File layout

```
youtube-skill/
├── README.md                          ← you are here
├── LICENSE                            ← MIT
├── SKILL.md                           ← how Claude invokes the pipeline
├── scripts/
│   ├── process_video.py               ← end-to-end pipeline
│   └── render_transcript.py           ← transcript markdown formatter
├── references/
│   └── troubleshooting.md             ← recovery steps for common failures
└── .gitignore
```

When something fails, the troubleshooting reference at `references/troubleshooting.md` documents the most common modes (metadata blocking, missing binaries, comment availability, parakeet silent failures) and the recovery path for each.

---

## License

MIT — see `LICENSE`.
