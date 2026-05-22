#!/usr/bin/env python3
"""Download/transcribe a YouTube video with retries and auto-cleanup."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

from render_transcript import write_transcript_markdown


APP_BROWSERS = {
    "safari": "/Applications/Safari.app",
    "chrome": "/Applications/Google Chrome.app",
    "brave": "/Applications/Brave Browser.app",
    "edge": "/Applications/Microsoft Edge.app",
    "firefox": "/Applications/Firefox.app",
}


class PipelineError(RuntimeError):
    pass


@dataclass
class Attempt:
    label: str
    command: list[str]


def eprint(*parts: object) -> None:
    print(*parts, file=sys.stderr)


def slugify(text: str, max_len: int = 50) -> str:
    out = []
    prev_dash = False
    for char in text.lower():
        if char.isalnum():
            out.append(char)
            prev_dash = False
        elif not prev_dash:
            out.append("-")
            prev_dash = True
    slug = "".join(out).strip("-")
    if not slug:
        slug = "video"
    return slug[:max_len].strip("-") or "video"


def format_duration(duration_seconds: int | None) -> str:
    if not duration_seconds or duration_seconds < 1:
        return "Unknown"
    hours, rem = divmod(int(duration_seconds), 3600)
    minutes, seconds = divmod(rem, 60)
    if hours:
        return f"{hours:02}:{minutes:02}:{seconds:02}"
    return f"{minutes:02}:{seconds:02}"


def format_upload_date(raw: str | None, fallback: str) -> str:
    if not raw:
        return fallback
    if len(raw) == 8 and raw.isdigit():
        return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]}"
    return fallback


def resolve_binary(explicit: str | None, candidates: Iterable[str], label: str) -> str:
    paths: list[str] = []
    if explicit:
        paths.append(explicit)
    paths.extend(candidates)
    for candidate in paths:
        if "/" in candidate:
            p = Path(candidate).expanduser()
            if p.exists():
                return str(p)
        else:
            found = shutil.which(candidate)
            if found:
                return found
    raise PipelineError(f"Missing dependency: {label}. Install it or pass --{label}-bin.")


def run_once(command: list[str], timeout: int, verbose: bool) -> subprocess.CompletedProcess[str]:
    if verbose:
        eprint(">", " ".join(command))
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def run_with_attempts(
    *,
    attempts: list[Attempt],
    timeout: int,
    verbose: bool,
    step: str,
) -> subprocess.CompletedProcess[str]:
    failures: list[str] = []
    for idx, attempt in enumerate(attempts, start=1):
        if verbose:
            eprint(f"[{step}] attempt {idx}/{len(attempts)} ({attempt.label})")
        result = run_once(attempt.command, timeout=timeout, verbose=verbose)
        if result.returncode == 0:
            return result
        tail = (result.stderr or result.stdout or "").strip().splitlines()[-4:]
        failures.append(f"{attempt.label}: {' | '.join(tail)}")
        if idx < len(attempts):
            time.sleep(min(2 * idx, 8))
    raise PipelineError(f"{step} failed after {len(attempts)} attempts. " + " || ".join(failures))


def find_audio_file(temp_dir: Path, video_id: str) -> Path:
    excluded_suffixes = {".part", ".info.json", ".txt", ".wav"}
    for path in sorted(temp_dir.glob(f"{video_id}.*"), key=lambda p: p.stat().st_mtime, reverse=True):
        if path.suffix in excluded_suffixes:
            continue
        if path.is_file():
            return path
    raise PipelineError("Could not find downloaded audio file.")


def detect_browsers(preferred: list[str]) -> list[str]:
    available: list[str] = []
    for browser in preferred:
        app_path = APP_BROWSERS.get(browser)
        if not app_path:
            continue
        if Path(app_path).exists():
            available.append(browser)
    return available


def yt_base_flags() -> list[str]:
    return [
        "--no-playlist",
        "--retries",
        "10",
        "--fragment-retries",
        "10",
        "--extractor-retries",
        "5",
        "--retry-sleep",
        "http:2:8",
        "--retry-sleep",
        "fragment:2:8",
        "--socket-timeout",
        "20",
        "--no-warnings",
    ]


def build_yt_attempts(
    *,
    yt_dlp_bin: str,
    operation_args: list[str],
    url: str,
    cookie_mode: str,
    browsers: list[str],
) -> list[Attempt]:
    plain = [
        Attempt(
            label="default",
            command=[yt_dlp_bin, *yt_base_flags(), *operation_args, url],
        ),
        Attempt(
            label="android-client",
            command=[
                yt_dlp_bin,
                *yt_base_flags(),
                "--extractor-args",
                "youtube:player_client=android,web",
                *operation_args,
                url,
            ],
        ),
    ]
    cookie_attempts: list[Attempt] = []
    for browser in browsers:
        cookie_attempts.extend(
            [
                Attempt(
                    label=f"cookies-{browser}",
                    command=[
                        yt_dlp_bin,
                        *yt_base_flags(),
                        "--cookies-from-browser",
                        browser,
                        *operation_args,
                        url,
                    ],
                ),
                Attempt(
                    label=f"cookies-{browser}-android-client",
                    command=[
                        yt_dlp_bin,
                        *yt_base_flags(),
                        "--cookies-from-browser",
                        browser,
                        "--extractor-args",
                        "youtube:player_client=android,web",
                        *operation_args,
                        url,
                    ],
                ),
            ]
        )
    if cookie_mode == "always":
        return cookie_attempts or plain
    if cookie_mode == "never":
        return plain
    return [*plain, *cookie_attempts]


def compact_comments(raw_comments: list[dict]) -> list[dict]:
    compact: list[dict] = []
    for item in raw_comments:
        compact.append(
            {
                "id": item.get("id"),
                "author": item.get("author"),
                "text": item.get("text"),
                "like_count": item.get("like_count"),
                "is_favorited": item.get("is_favorited"),
                "parent": item.get("parent"),
                "timestamp": item.get("timestamp"),
            }
        )
    return compact


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="YouTube video URL")
    parser.add_argument("--output-root", type=Path, default=Path.home() / "Documents/Work/00-Inbox")
    parser.add_argument("--cookie-mode", choices=["auto", "always", "never"], default="auto")
    parser.add_argument("--cookie-browsers", default="safari,chrome,brave,edge,firefox")
    parser.add_argument("--yt-dlp-bin")
    parser.add_argument("--parakeet-bin")
    parser.add_argument("--ffmpeg-bin")
    parser.add_argument("--timeout-seconds", type=int, default=1800)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--keep-temp", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    yt_dlp_bin = resolve_binary(args.yt_dlp_bin, ["/opt/homebrew/bin/yt-dlp", "yt-dlp"], "yt-dlp")
    parakeet_bin = resolve_binary(
        args.parakeet_bin,
        [str(Path.home() / ".local/bin/parakeet-mlx"), "parakeet-mlx"],
        "parakeet",
    )
    ffmpeg_bin = resolve_binary(args.ffmpeg_bin, ["/opt/homebrew/bin/ffmpeg", "ffmpeg"], "ffmpeg")

    preferred_browsers = [part.strip().lower() for part in args.cookie_browsers.split(",") if part.strip()]
    available_browsers = detect_browsers(preferred_browsers)
    if args.cookie_mode == "always" and not available_browsers:
        raise PipelineError(
            "cookie-mode=always requested, but no configured browsers were found. "
            "Set --cookie-browsers or use --cookie-mode auto."
        )

    warnings: list[str] = []
    date_processed = date.today().isoformat()
    out_root = args.output_root.expanduser()
    transcripts_dir = out_root / "You-Tube-transcripts"
    comments_dir = transcripts_dir / "_comments"

    temp_manager: tempfile.TemporaryDirectory[str] | None = None
    temp_dir: Path
    if args.keep_temp:
        temp_dir = Path(tempfile.mkdtemp(prefix="youtube-processor-"))
    else:
        temp_manager = tempfile.TemporaryDirectory(prefix="youtube-processor-")
        temp_dir = Path(temp_manager.name)

    try:
        metadata_attempts = build_yt_attempts(
            yt_dlp_bin=yt_dlp_bin,
            operation_args=["--dump-single-json", "--skip-download"],
            url=args.url,
            cookie_mode=args.cookie_mode,
            browsers=available_browsers,
        )
        metadata_result = run_with_attempts(
            attempts=metadata_attempts,
            timeout=args.timeout_seconds,
            verbose=args.verbose,
            step="metadata",
        )
        metadata = json.loads(metadata_result.stdout)
        video_id = metadata.get("id")
        if not video_id:
            raise PipelineError("yt-dlp metadata response did not include a video id.")
        title = metadata.get("title") or "Untitled Video"
        channel = metadata.get("channel") or "Unknown Channel"
        duration_string = metadata.get("duration_string") or format_duration(metadata.get("duration"))
        date_published = format_upload_date(metadata.get("upload_date"), fallback=date_processed)
        slug = slugify(title)

        raw_audio_template = temp_dir / f"{video_id}.%(ext)s"
        audio_attempts = build_yt_attempts(
            yt_dlp_bin=yt_dlp_bin,
            operation_args=["-f", "bestaudio/best", "-o", str(raw_audio_template)],
            url=args.url,
            cookie_mode=args.cookie_mode,
            browsers=available_browsers,
        )
        run_with_attempts(
            attempts=audio_attempts,
            timeout=args.timeout_seconds,
            verbose=args.verbose,
            step="audio-download",
        )
        downloaded_audio = find_audio_file(temp_dir, video_id)
        wav_path = temp_dir / f"{video_id}.wav"
        ffmpeg_result = run_once(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(downloaded_audio),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                str(wav_path),
            ],
            timeout=args.timeout_seconds,
            verbose=args.verbose,
        )
        if ffmpeg_result.returncode != 0:
            raise PipelineError((ffmpeg_result.stderr or ffmpeg_result.stdout).strip() or "ffmpeg conversion failed")

        comments_file: Path | None = None
        comments_attempts = build_yt_attempts(
            yt_dlp_bin=yt_dlp_bin,
            operation_args=[
                "--write-comments",
                "--extractor-args",
                "youtube:max_comments=100,comment_sort=top",
                "--skip-download",
                "-o",
                str(temp_dir / "%(id)s"),
            ],
            url=args.url,
            cookie_mode=args.cookie_mode,
            browsers=available_browsers,
        )
        try:
            run_with_attempts(
                attempts=comments_attempts,
                timeout=args.timeout_seconds,
                verbose=args.verbose,
                step="comments",
            )
            info_path = temp_dir / f"{video_id}.info.json"
            if info_path.exists():
                info_payload = json.loads(info_path.read_text(encoding="utf-8"))
                raw_comments = info_payload.get("comments") or []
                if raw_comments:
                    comments_dir.mkdir(parents=True, exist_ok=True)
                    comments_file = comments_dir / f"{date_processed}-{slug}-comments.json"
                    comments_file.write_text(
                        json.dumps(
                            {
                                "video_id": video_id,
                                "url": args.url,
                                "title": title,
                                "channel": channel,
                                "fetched_at": datetime.now().isoformat(timespec="seconds"),
                                "comments": compact_comments(raw_comments),
                            },
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                else:
                    warnings.append("comments-unavailable")
            else:
                warnings.append("comments-file-missing")
        except PipelineError:
            warnings.append("comments-fetch-failed")

        start = time.perf_counter()
        transcription_result = run_once(
            [
                parakeet_bin,
                str(wav_path),
                "--output-dir",
                str(temp_dir),
                "--output-format",
                "txt",
            ],
            timeout=args.timeout_seconds,
            verbose=args.verbose,
        )
        transcription_seconds = round(time.perf_counter() - start, 2)
        if transcription_result.returncode != 0:
            raise PipelineError(
                (transcription_result.stderr or transcription_result.stdout).strip() or "parakeet transcription failed"
            )
        transcript_txt = temp_dir / f"{video_id}.txt"
        if not transcript_txt.exists():
            raise PipelineError(f"Expected transcript text file at {transcript_txt}, but none was created.")
        transcript_text = transcript_txt.read_text(encoding="utf-8")

        transcripts_dir.mkdir(parents=True, exist_ok=True)
        transcript_path = transcripts_dir / f"{date_processed}-{slug}-transcript.md"
        write_transcript_markdown(
            output_path=transcript_path,
            title=title,
            url=args.url,
            channel=channel,
            date_published=date_published,
            date_processed=date_processed,
            duration=duration_string,
            transcript_text=transcript_text,
        )

        output_payload = {
            "status": "ok",
            "video_id": video_id,
            "url": args.url,
            "title": title,
            "channel": channel,
            "slug": slug,
            "date_published": date_published,
            "date_processed": date_processed,
            "duration": duration_string,
            "transcript_path": str(transcript_path),
            "comments_path": str(comments_file) if comments_file else None,
            "transcription_seconds": transcription_seconds,
            "temp_dir": str(temp_dir) if args.keep_temp else None,
            "warnings": warnings,
        }
        encoded = json.dumps(output_payload, indent=2)
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(encoded + "\n", encoding="utf-8")
        print(encoded)
        return 0

    finally:
        if temp_manager is not None:
            temp_manager.cleanup()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PipelineError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        raise SystemExit(1)
