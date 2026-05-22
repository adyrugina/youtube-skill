#!/usr/bin/env python3
"""Render transcript markdown in the legacy /youtube format."""

from __future__ import annotations

import argparse
from pathlib import Path


def yaml_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def build_transcript_markdown(
    *,
    title: str,
    url: str,
    channel: str,
    date_published: str,
    date_processed: str,
    duration: str,
    transcript_text: str,
) -> str:
    return (
        "---\n"
        f'title: "{yaml_escape(title)}"\n'
        f"url: {url}\n"
        f'channel: "{yaml_escape(channel)}"\n'
        f"date_published: {date_published}\n"
        f"date_processed: {date_processed}\n"
        f'duration: "{yaml_escape(duration)}"\n'
        "type: transcript\n"
        "---\n\n"
        f"# {title}\n\n"
        f"{transcript_text.strip()}\n"
    )


def write_transcript_markdown(
    *,
    output_path: Path,
    title: str,
    url: str,
    channel: str,
    date_published: str,
    date_processed: str,
    duration: str,
    transcript_text: str,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        build_transcript_markdown(
            title=title,
            url=url,
            channel=channel,
            date_published=date_published,
            date_processed=date_processed,
            duration=duration,
            transcript_text=transcript_text,
        ),
        encoding="utf-8",
    )
    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--channel", required=True)
    parser.add_argument("--date-published", required=True)
    parser.add_argument("--date-processed", required=True)
    parser.add_argument("--duration", required=True)
    parser.add_argument("--output", required=True, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--transcript-file", type=Path)
    group.add_argument("--transcript-text")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.transcript_file:
        transcript_text = args.transcript_file.read_text(encoding="utf-8")
    else:
        transcript_text = args.transcript_text
    write_transcript_markdown(
        output_path=args.output,
        title=args.title,
        url=args.url,
        channel=args.channel,
        date_published=args.date_published,
        date_processed=args.date_processed,
        duration=args.duration,
        transcript_text=transcript_text,
    )
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
