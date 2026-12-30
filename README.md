# 📥 YT Downloader for Android
 
A small, clean Android app that downloads video or audio from a link. Share a
video straight from the YouTube app, pick a quality (or an exact format) and
tap **Download**.
 
Built with Python: [Flet](https://flet.dev) for the interface,
[yt-dlp](https://github.com/yt-dlp/yt-dlp) for downloading and
[PyAV](https://github.com/PyAV-Org/PyAV) for merging video, audio and subtitles.
 
## ✨ Features
 
- 🔗 **Share to download.** Share a link from YouTube (or any app) to *YT Downloader*
  and it fills in the link for you.
- 🎚️ **Quality chips.** Best, 1080p, 720p, 480p or Audio only.
- 🎛️ **Format picker.** Tap **Choose format** to see the available video and audio
  formats (resolution, fps, codec, extension, estimated size, like `yt-dlp -F`)
  and pick your own video + audio combination.
- ⚡ **Faster downloads.** Video and audio download at the same time, and streamed
  formats use parallel fragments. Live speed and time left are shown.
- ⏯️ **Pause, resume and cancel.** Cancelling deletes the partial files.
- 🔔 **Notifications.** Progress and completion notifications, and a foreground
  service so a download keeps running when you leave the app.
- 💬 **Subtitles.** English subtitles are embedded in the video when available.
- 🔄 **Auto reset.** The screen clears itself after a download, ready for the next link.
 
## 📱 Screens

<table>
  <tr>
    <th align="center">🏠 Home</th>
    <th align="center">🎛️ Format picker</th>
    <th align="center">⬇️ Downloading</th>
  </tr>
  <tr>
    <td align="center"><img src="https://github.com/user-attachments/assets/784c3b6c-896c-4643-8d83-b6b2f8009c96" width="240" alt="Home"></td>
    <td align="center"><img src="https://github.com/user-attachments/assets/cd7c6242-ad7d-4660-b2f9-bff91b9ecd3a" width="240" alt="Format picker"></td>
    <td align="center"><img src="https://github.com/user-attachments/assets/6aa8c685-ce42-4ca5-add9-6594367f1e9d" width="240" alt="Downloading"></td>
  </tr>
</table>
 
## ⬇️ Download
 
Get the latest APK from the
[**Releases** page](../../releases/latest) 👉 open the newest release and
download the file ending in `.apk` under **Assets**.
 
## 📲 Install
 
1. Copy the APK to your phone (or download it there directly).
2. Open it and allow installing from your browser or file manager when Android asks.
3. If an older build is installed, **uninstall it first**. Each build is signed
   with its own key, so Android won't update over a different one.
 
The APK is built for 64-bit ARM phones (`arm64-v8a`), which covers almost every
phone made in the last several years.
 
## 🛠️ Build it yourself
 
You need Python 3.12 or newer and Git. Commands are for Git Bash on Windows.
 
```bash
git clone <this repository>
cd YT-Downloader-for-Android
 
python -m venv venv
source venv/Scripts/activate        # on Linux/macOS: source venv/bin/activate
pip install -r requirements-pc.txt
 
flet build apk --arch arm64-v8a --split-per-abi --yes
```
 
The first build downloads Flutter, the Android SDK and Gradle, so it takes a
while and needs a few GB of disk space. The APK ends up in `build/apk/`.
 
On Windows, turn on **Developer Mode** (Settings, System, For developers) before
building, because Flutter needs symlink support.
 
To try the interface on a computer first (sharing and notifications only work
on Android):
 
```bash
flet run src/main.py
```
 
## 🚀 Using the app
 
1. Paste a link, or share one from the YouTube app.
2. Choose a quality chip, or tap **Choose format** for an exact selection.
3. Tap **Download**. Pause, resume or cancel from the progress card.
4. Find the file in `Download/YTDownloader`.
 
## 🗂️ Project layout
 
```
src/
  main.py       Interface and format picker
  engine.py     Download logic: yt-dlp options, parallel download, merging
  notifier.py   Notifications, foreground service, wake lock
  share.py      Receives links shared from other apps
  assets/       App icon
extensions/
  flet_share_link/   Small Android plugin that adds the app to the Share menu
pyproject.toml  App name, version, permissions and dependencies
```
 
## 💡 Good to know
 
- Single videos only. Playlists and live streams are not supported.
- No JavaScript runtime is bundled, so YouTube may offer fewer formats than
  desktop yt-dlp does. Newer yt-dlp versions help; rebuild to update it.
- Some formats (for example AV1 or VP9) may not play in every video player.
  H.264 + AAC plays everywhere.
- Can't play a downloaded file? Open it with [VLC](https://www.videolan.org/vlc/),
  a free player for Android that handles almost any video or audio format.
- Only public videos work. Age-restricted, private and members-only videos
  need a login, which the app does not support.
- If downloads stop working, rebuild the app with the newest yt-dlp. Sites
  change often.
 
## 🤖 AI disclosure
 
This app was built with the help of AI. The code was written with
[Claude](https://claude.ai) (by Anthropic), guided and tested by the project
owner. Review the code before relying on it.
 
## ⚖️ Legal
 
For personal use. Only download content you own or have permission to download,
and respect the terms of the sites you use. This project is not affiliated with
YouTube or Google.
 
## 📄 License
 
GPL-3.0. See [LICENSE](LICENSE).
 
