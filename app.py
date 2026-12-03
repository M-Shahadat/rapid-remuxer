"""Rapid Remuxer: attach soft subtitle tracks to a video without re-encoding."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

import streamlit as st

from remux import (
    DEFAULT_LANGUAGE,
    LANGUAGES,
    SUBTITLE_EXTENSIONS,
    VIDEO_EXTENSIONS,
    RemuxError,
    SubtitleTrack,
    output_filename,
    remux,
)

CUE_STYLE = """
<style>
    video::cue {
        background: transparent !important;
        color: #ffffff;
        font-family: "Trebuchet MS", "Lucida Grande", sans-serif;
        font-size: 2.8rem;
        font-weight: bold;
        text-shadow:
            2px 2px 0 #000,
            -2px -2px 0 #000,
            2px -2px 0 #000,
            -2px 2px 0 #000,
            0px 2px 4px rgba(0, 0, 0, 0.8);
    }
</style>
"""

# SRT uses a comma before the milliseconds, WebVTT uses a dot. Only timestamps
# are rewritten, so commas inside the dialogue survive.
_SRT_TIMESTAMP = re.compile(r"(\d{2}:\d{2}:\d{2}),(\d{3})")


def decode_subtitle(raw: bytes) -> str:
    """Decode subtitle bytes, falling back to Latin-1 for non-UTF-8 files."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def to_webvtt(raw: bytes, filename: str) -> str:
    """Return WebVTT text the browser's `<track>` element can display."""
    text = decode_subtitle(raw)
    if filename.lower().endswith(".vtt"):
        return text
    return "WEBVTT\n\n" + _SRT_TIMESTAMP.sub(r"\1.\2", text)


def language_label(filename: str) -> str:
    """Guess the language from the filename, e.g. `movie.spanish.srt`."""
    lowered = filename.lower()
    for name in LANGUAGES:
        if name.lower() in lowered or f".{LANGUAGES[name]}." in lowered:
            return name
    return DEFAULT_LANGUAGE


st.set_page_config(page_title="Rapid Remuxer", page_icon="⚡")
st.title("Rapid Remuxer")
st.write(
    "Add soft subtitle tracks to a video in seconds. Streams are copied, "
    "never re-encoded, so quality stays identical."
)

if "download" not in st.session_state:
    st.session_state.download = None

uploaded_video = st.file_uploader(
    f"1. Upload video ({', '.join(VIDEO_EXTENSIONS).upper()})",
    type=list(VIDEO_EXTENSIONS),
)
uploaded_subtitles = st.file_uploader(
    f"2. Upload subtitles ({', '.join(SUBTITLE_EXTENSIONS).upper()}) — one file per language",
    type=list(SUBTITLE_EXTENSIONS),
    accept_multiple_files=True,
)

if uploaded_video and uploaded_subtitles:
    st.subheader("Subtitle tracks")
    st.caption("The first track is marked as the default in the output file.")

    selections: list[tuple[str, bool]] = []
    for index, subtitle in enumerate(uploaded_subtitles):
        name_column, language_column, forced_column = st.columns([3, 2, 1])
        name_column.text_input(
            "File",
            value=subtitle.name,
            disabled=True,
            key=f"name_{index}",
            label_visibility="collapsed" if index else "visible",
        )
        language = language_column.selectbox(
            "Language",
            options=list(LANGUAGES),
            index=list(LANGUAGES).index(language_label(subtitle.name)),
            key=f"language_{index}",
            label_visibility="collapsed" if index else "visible",
        )
        forced = forced_column.checkbox(
            "Forced",
            key=f"forced_{index}",
            label_visibility="visible" if index == 0 else "collapsed",
        )
        selections.append((language, forced))

    st.divider()
    st.subheader("Browser preview")
    st.markdown(CUE_STYLE, unsafe_allow_html=True)
    st.video(
        uploaded_video,
        format="video/mp4",
        subtitles={
            f"{language} — {subtitle.name}": to_webvtt(subtitle.getvalue(), subtitle.name)
            for subtitle, (language, _) in zip(uploaded_subtitles, selections)
        },
    )

    st.divider()
    st.subheader("Export")

    if st.button("Process & remux video", type="primary"):
        progress_bar = st.progress(0.0, text="Starting FFmpeg…")

        # A per-run temporary directory keeps concurrent users isolated.
        with tempfile.TemporaryDirectory(prefix="rapid-remux-") as workspace_name:
            workspace = Path(workspace_name)
            video_path = workspace / f"input{Path(uploaded_video.name).suffix}"
            video_path.write_bytes(uploaded_video.getbuffer())

            tracks: list[SubtitleTrack] = []
            for index, (subtitle, (language, forced)) in enumerate(
                zip(uploaded_subtitles, selections)
            ):
                subtitle_path = workspace / f"track_{index}{Path(subtitle.name).suffix}"
                subtitle_path.write_bytes(subtitle.getbuffer())
                tracks.append(
                    SubtitleTrack(path=subtitle_path, language_name=language, forced=forced)
                )

            download_name = output_filename(uploaded_video.name)
            output_path = workspace / download_name

            try:
                remux(
                    video_path,
                    tracks,
                    output_path,
                    on_progress=lambda fraction: progress_bar.progress(
                        fraction, text=f"Remuxing… {fraction:.0%}"
                    ),
                )
                st.session_state.download = (download_name, output_path.read_bytes())
                progress_bar.empty()
                st.success(f"Done. {len(tracks)} subtitle track(s) added.")
            except RemuxError as error:
                progress_bar.empty()
                st.session_state.download = None
                st.error(str(error))

if st.session_state.download:
    download_name, video_bytes = st.session_state.download
    st.download_button(
        label=f"Download {download_name}",
        data=video_bytes,
        file_name=download_name,
        mime="video/mp4",
    )
