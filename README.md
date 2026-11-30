# YT Downloader for Android

Download video or audio from a link. Share a video from the YouTube app to
**YT Downloader**, choose a quality and tap Download.

## Get the APK (built by GitHub)

Push to `main`, open the repository's **Actions** tab, open the finished
**Build APK** run and download **YTDownloader-apk**. Unzip it and install the
file with `arm64-v8a` in its name.

Each online build is signed with a new temporary key, so uninstall the old app
before installing a new build.

## Run on a PC or build locally

    python -m venv .venv
    source .venv/Scripts/activate        # Git Bash on Windows
    pip install -r requirements-pc.txt
    flet run src/main.py                 # test on the PC (no sharing there)
    flet build apk --split-per-abi

## Good to know

- Files are saved to Download/YTDownloader (Android 11+).
- Android shows progress and completion notifications.
- Single videos only. English subtitles are embedded when available.
- No JavaScript runtime is used, so some YouTube formats may be missing.
- For personal use. Only download content you have permission to download.

Licensed under GPL-3.0.
