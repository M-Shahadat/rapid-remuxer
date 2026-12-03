"""FFmpeg remuxing helpers: soft-subtitle multiplexing with progress reporting.

The module keeps all FFmpeg knowledge in one place so the Streamlit layer in
``app.py`` only deals with uploads and widgets.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

# ISO 639-2/B codes, the form FFmpeg writes into container metadata.
LANGUAGES: dict[str, str] = {
    "English": "eng",
    "Arabic": "ara",
    "Bengali": "ben",
    "Chinese": "chi",
    "Dutch": "dut",
    "French": "fre",
    "German": "ger",
    "Hindi": "hin",
    "Indonesian": "ind",
    "Italian": "ita",
    "Japanese": "jpn",
    "Korean": "kor",
    "Portuguese": "por",
    "Russian": "rus",
    "Spanish": "spa",
    "Thai": "tha",
    "Turkish": "tur",
    "Urdu": "urd",
    "Vietnamese": "vie",
    "Undetermined": "und",
}

DEFAULT_LANGUAGE = "English"

# Containers we can write a soft subtitle track into, and the codec each needs.
SUBTITLE_CODEC_BY_CONTAINER: dict[str, str] = {
    ".mp4": "mov_text",
    ".m4v": "mov_text",
    ".mov": "mov_text",
    ".mkv": "srt",
}

VIDEO_EXTENSIONS: tuple[str, ...] = ("mp4", "m4v", "mov", "mkv")
SUBTITLE_EXTENSIONS: tuple[str, ...] = ("srt", "vtt")

_DURATION_PATTERN = re.compile(r"Duration:\s*(\d+):(\d{2}):(\d{2}(?:\.\d+)?)")


class RemuxError(RuntimeError):
    """FFmpeg exited with a non-zero status."""


@dataclass(frozen=True)
class SubtitleTrack:
    """One subtitle file plus the metadata written into the output container."""

    path: Path
    language_name: str
    forced: bool = False

    @property
    def language_code(self) -> str:
        return LANGUAGES.get(self.language_name, "und")


def ffmpeg_executable() -> str:
    """Prefer the binary shipped next to the app, else the one on PATH."""
    local_binary = Path(__file__).with_name("ffmpeg")
    if local_binary.exists():
        return str(local_binary)
    return shutil.which("ffmpeg") or "ffmpeg"


def subtitle_codec_for(container_suffix: str) -> str:
    """Return the subtitle codec that `container_suffix` supports."""
    try:
        return SUBTITLE_CODEC_BY_CONTAINER[container_suffix.lower()]
    except KeyError:
        raise RemuxError(f"Unsupported output container: {container_suffix}") from None


def output_filename(video_name: str) -> str:
    """`holiday.mkv` -> `holiday.subbed.mkv`, so downloads stay recognisable."""
    stem, suffix = os.path.splitext(os.path.basename(video_name))
    return f"{stem}.subbed{suffix or '.mp4'}"


def probe_duration(video_path: Path) -> float | None:
    """Total length in seconds, read from FFmpeg's own report.

    FFprobe is not bundled with the app, so the duration comes from the banner
    FFmpeg prints when it opens the file.
    """
    result = subprocess.run(
        [ffmpeg_executable(), "-hide_banner", "-i", str(video_path)],
        capture_output=True,
        text=True,
    )
    match = _DURATION_PATTERN.search(result.stderr)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def build_command(
    video_path: Path,
    tracks: Sequence[SubtitleTrack],
    output_path: Path,
) -> list[str]:
    """Assemble the FFmpeg call that copies every stream and adds the subtitles."""
    command: list[str] = [ffmpeg_executable(), "-hide_banner", "-y", "-i", str(video_path)]
    for track in tracks:
        command += ["-i", str(track.path)]

    command += ["-map", "0:v", "-map", "0:a?"]
    for index, _ in enumerate(tracks, start=1):
        command += ["-map", f"{index}:s"]

    command += [
        "-c:v",
        "copy",
        "-c:a",
        "copy",
        "-c:s",
        subtitle_codec_for(output_path.suffix),
    ]

    for index, track in enumerate(tracks):
        command += [
            f"-metadata:s:s:{index}",
            f"language={track.language_code}",
            f"-metadata:s:s:{index}",
            f"title={track.language_name}",
            f"-metadata:s:s:{index}",
            f"handler_name={track.language_name}",
        ]
        # Only the first track is the default one; "forced" is independent of that.
        flags = (["default"] if index == 0 else []) + (["forced"] if track.forced else [])
        command += [f"-disposition:s:{index}", "+".join(flags) or "0"]

    command += ["-progress", "pipe:1", "-nostats", str(output_path)]
    return command


def _progress_fractions(stdout: Iterable[str], duration: float | None):
    """Yield 0.0-1.0 progress values from FFmpeg's `-progress` key=value stream."""
    if not duration:
        return
    for line in stdout:
        key, separator, value = line.strip().partition("=")
        if separator and key == "out_time_us" and value.isdigit():
            yield min(int(value) / 1_000_000 / duration, 1.0)


def remux(
    video_path: Path,
    tracks: Sequence[SubtitleTrack],
    output_path: Path,
    on_progress: Callable[[float], None] | None = None,
) -> Path:
    """Copy all streams of `video_path` and attach `tracks` as soft subtitles.

    `on_progress` receives a fraction between 0.0 and 1.0 while FFmpeg runs.
    """
    if not tracks:
        raise RemuxError("Add at least one subtitle file before remuxing.")

    duration = probe_duration(video_path) if on_progress else None
    command = build_command(video_path, tracks, output_path)

    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as error_log:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=error_log,
            text=True,
            bufsize=1,
        )
        assert process.stdout is not None
        for fraction in _progress_fractions(process.stdout, duration):
            if on_progress:
                on_progress(fraction)
        process.wait()

        if process.returncode != 0:
            error_log.seek(0)
            raise RemuxError(error_log.read().strip() or "FFmpeg failed without output.")

    if on_progress:
        on_progress(1.0)
    return output_path
