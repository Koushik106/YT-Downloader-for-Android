# YT Downloader for Android

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-pc.txt
    .venv\Scripts\flet run src/main.py                # test on the PC
    .venv\Scripts\flet build apk --split-per-abi      # build the APK

- Files are saved to Download/YTDownloader (Android 11+).
- Android shows progress and completion notifications.
- Single videos only. English subtitles are embedded in the video.
- No JavaScript runtime is used, so some YouTube formats may be missing.
- For personal use. Only download content you have permission to download.

Licensed under GPL-3.0.
