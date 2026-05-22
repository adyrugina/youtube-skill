# YouTube Processor Troubleshooting

## Common failures

### `metadata failed after ... attempts`
- Cause: YouTube request blocking, network instability, or extractor drift.
- Action:
  1. Update `yt-dlp` (`brew upgrade yt-dlp`).
  2. Re-run with `--cookie-mode auto` (default) or `--cookie-mode always`.
  3. Re-run with `--verbose` and inspect the last attempt label in the error.

### `Missing dependency: yt-dlp/parakeet/ffmpeg`
- Cause: Binary not installed in expected location.
- Action:
  1. Install missing tool.
  2. Or pass explicit binary path (`--yt-dlp-bin`, `--parakeet-bin`, `--ffmpeg-bin`).

### `comments-fetch-failed` warning
- Cause: Comments disabled, unavailable, or blocked.
- Behavior: Pipeline still succeeds and writes transcript.
- Action: In summary output, include:
  `*Comments were disabled or unavailable for this video.*`

### `Expected transcript text file ... none was created`
- Cause: `parakeet-mlx` failed silently or output format mismatch.
- Action:
  1. Run once with `--keep-temp --verbose` and inspect `temp_dir`.
  2. Run `parakeet-mlx` manually on the `.wav` file from that temp directory.

## Reliability defaults
- Use `tempfile.TemporaryDirectory` by default to avoid manual `rm /tmp/*`.
- Use retries and backoff for every `yt-dlp` stage.
- Continue on comment failures to avoid blocking transcript generation.
