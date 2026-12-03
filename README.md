# Rapid Remuxer

**Live app: https://rapid-remux.streamlit.app/**

Drop in a video and subtitle files, and get one file back. Nothing is re-encoded, so it finishes in seconds and quality never changes. Subtitles stay switchable in the player, never burned into the picture.

## What it does

- Takes one video (MP4, M4V, MOV, MKV) and one or more subtitle files (SRT, VTT).
- Previews the video in the browser with the subtitles on top.
- Writes every subtitle file into the video as its own soft track.
- Tags each track with a language, picked from the filename and editable in the app.
- Marks the first track as default, and any track you choose as forced.
- Names the download after your file, like `holiday.subbed.mkv`.

## Run it locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

FFmpeg is required. The app uses an `ffmpeg` binary next to `app.py` if there is one, otherwise the one on your PATH.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit interface: uploads, preview, progress, download |
| `remux.py` | FFmpeg command building, progress parsing, language codes |
| `packages.txt` | Installs FFmpeg on Streamlit Community Cloud |
