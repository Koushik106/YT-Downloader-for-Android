"""Download logic. No UI code here."""

import hashlib
import heapq
import html
import os
import re
import shutil
import tempfile
import threading
import time
from fractions import Fraction
from pathlib import Path

# Label -> preferred resolution (None means the highest available)
QUALITIES = {"Best": None, "1080p": 1080, "720p": 720, "480p": 480, "Audio": None}


class DownloadCancelled(Exception):
    pass


class QuietLogger:
    def debug(self, message):
        pass

    def warning(self, message):
        print(message)

    def error(self, message):
        print(message)


AUDIO_EXTENSIONS = {"m4a", "mp3", "opus", "ogg", "aac", "flac", "wav"}


def extract_link(text: str) -> str:
    """Find the first web link in shared or pasted text."""
    match = re.search(r"https?://[^\s<>\"']+", text or "", re.IGNORECASE)
    return match.group(0).rstrip(".,;:!?)]}") if match else ""


def _codec_name(codec) -> str:
    codec = (codec or "").lower()
    if codec in ("", "none"):
        return ""
    for start, name in (
        ("av01", "AV1"),
        ("vp09", "VP9"),
        ("vp9", "VP9"),
        ("avc", "H.264"),
        ("h264", "H.264"),
        ("hev", "H.265"),
        ("hvc", "H.265"),
        ("mp4a", "AAC"),
        ("aac", "AAC"),
        ("opus", "Opus"),
        ("vorbis", "Vorbis"),
        ("ec-3", "E-AC3"),
        ("ac-3", "AC3"),
    ):
        if codec.startswith(start):
            return name
    return codec.split(".")[0]


def describe_formats(info: dict) -> list:
    """Turn yt-dlp's format list into simple rows for the picker."""
    duration = info.get("duration") or 0
    rows = []
    for f in info.get("formats") or []:
        if (
            f.get("ext") == "mhtml"
            or f.get("protocol") == "mhtml"
            or "storyboard" in str(f.get("format_note", "")).lower()
        ):
            continue
        vcodec, acodec = f.get("vcodec"), f.get("acodec")
        has_video = vcodec not in (None, "none") or (vcodec is None and f.get("height"))
        has_audio = acodec not in (None, "none")
        if not has_video and not has_audio:
            continue
        size = f.get("filesize") or f.get("filesize_approx") or 0
        estimated = False
        if not size and f.get("tbr") and duration:
            size, estimated = f["tbr"] * 1000 / 8 * duration, True
        note = f.get("format_note") or ""
        named = re.match(r"(\d+)p", note)
        edges = [e for e in (f.get("width"), f.get("height")) if e]
        res = int(named.group(1)) if named else min(edges, default=0)
        rows.append(
            {
                "id": str(f["format_id"]),
                "kind": (
                    "both"
                    if has_video and has_audio
                    else "video" if has_video else "audio"
                ),
                "height": f.get("height") or 0,
                "fps": f.get("fps") or 0,
                "vcodec": _codec_name(vcodec),
                "acodec": _codec_name(acodec),
                "ext": f.get("ext") or "",
                "size": int(size or 0),
                "estimated": estimated or not f.get("filesize"),
                "rate": f.get("abr") or f.get("tbr") or 0,
                "note": note,
                "res": res,
            }
        )
    rows.sort(key=lambda r: (r["height"], r["fps"], r["rate"]), reverse=True)
    return rows


def list_formats(url: str) -> dict:
    """Fetch the available formats for one video, like `yt-dlp -F`."""
    import yt_dlp

    options = {
        "listformats": True,  # list only, don't pick a format
        "noplaylist": True,
        "extract_flat": "in_playlist",
        "retries": 5,
        "socket_timeout": 30,
        "js_runtimes": {},
        "logger": QuietLogger(),
        "noprogress": True,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") == "playlist":
        raise RuntimeError("Playlists aren't supported. Paste a single video link.")
    if info.get("is_live"):
        raise RuntimeError("This is live")
    return {"title": info.get("title") or "video", "formats": describe_formats(info)}


def format_bytes(num) -> str:
    if not num or num <= 0:
        return "—"
    size = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def format_seconds(seconds) -> str:
    if seconds is None or seconds < 0:
        return "—"
    mins, secs = divmod(int(seconds), 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}h {mins:02d}m"
    return f"{mins}m {secs:02d}s" if mins else f"{secs}s"


def simple_error(raw: str) -> str:
    msg = raw.lower()
    rules = [
        (
            ("http error 429", "too many requests"),
            "Too many requests. Wait a while, then retry.",
        ),
        (("not a bot",), "YouTube wants a bot check. Wait a while, then retry."),
        (
            ("confirm your age", "age-restricted"),
            "Age-restricted videos can't be downloaded.",
        ),
        (
            ("private video", "members-only", "sign in"),
            "This video needs a login. Only public videos are supported.",
        ),
        (
            ("not available in your country", "geo restrict", "geo-restrict"),
            "This video is blocked in your region.",
        ),
        (
            ("live event", "premieres in", "is live"),
            "Live streams and premieres aren't supported yet.",
        ),
        (
            ("video unavailable", "has been removed"),
            "This video is unavailable or was removed.",
        ),
        (("unsupported url", "not a valid url"), "That link isn't valid or supported."),
        (
            ("requested format is not available", "no video formats"),
            "No downloadable format found. Try another quality or update the app.",
        ),
        (("no space left",), "Not enough free storage."),
        (("permission denied",), "The app isn't allowed to save the file."),
        (
            ("timed out", "failed to resolve", "connection", "network is unreachable"),
            "Network problem. Check your internet and retry.",
        ),
    ]
    for needles, text in rules:
        if any(n in msg for n in needles):
            return text
    return "Download failed: " + raw.replace("ERROR: ", "")[:160]


def save_directory(is_android: bool) -> Path:
    """Public Downloads folder, or private app storage if Android refuses."""
    if not is_android:
        folder = Path.home() / "Downloads"
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    public = Path("/storage/emulated/0/Download/YTDownloader")
    try:
        public.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=public):
            pass
        return public
    except OSError:
        base = os.environ.get("FLET_APP_STORAGE_DATA") or tempfile.gettempdir()
        private = Path(base) / "downloads"
        private.mkdir(parents=True, exist_ok=True)
        return private


TIMING = re.compile(
    r"((?:\d+:)?\d{1,2}:\d{2}[.,]\d{3})\s*-->\s*((?:\d+:)?\d{1,2}:\d{2}[.,]\d{3})"
)


def _milliseconds(stamp: str) -> int:
    seconds = 0.0
    for piece in stamp.replace(",", ".").split(":"):
        seconds = seconds * 60 + float(piece)
    return round(seconds * 1000)


def parse_subtitles(text: str, rolling: bool = False) -> list:
    """Read SRT or WebVTT into [start_ms, end_ms, text] cues.

    rolling=True removes the repeated lines in automatic WebVTT captions.
    """
    cues = []
    previous = []
    lines = text.replace("\ufeff", "").splitlines()
    index = 0
    while index < len(lines):
        match = TIMING.search(lines[index])
        index += 1
        if not match:
            continue
        body = []
        while index < len(lines) and lines[index] != "":
            if TIMING.search(lines[index]):
                break
            clean = html.unescape(re.sub(r"<[^>]*>", "", lines[index])).strip()
            if clean and not (
                index + 1 < len(lines)
                and clean.isdigit()
                and TIMING.search(lines[index + 1])
            ):
                body.append(clean)
            index += 1
        shown = [x for x in body if x not in previous] if rolling else body
        if body:
            previous = body
        start, end = map(_milliseconds, match.groups())
        if shown and end > start:
            cues.append([start, end, "\n".join(shown)])
    cues.sort(key=lambda cue: cue[0])
    # MP4 subtitles can't overlap, so end each cue when the next one starts
    for cue, following in zip(cues, cues[1:]):
        cue[1] = min(cue[1], following[0])
    return [cue for cue in cues if cue[1] > cue[0]]


def _subtitle_packets(cues, stream):
    """Build MP4 timed-text packets: 2-byte length, then UTF-8 text."""
    import av

    position = 0
    entries = []
    for start, end, text in cues:
        if start > position:
            entries.append((position, start, ""))  # blank gap between lines
        entries.append((start, end, text))
        position = end
    for start, end, text in entries:
        data = text.encode()[:65535]
        packet = av.Packet(len(data).to_bytes(2, "big") + data)
        packet.pts = packet.dts = start
        packet.duration = end - start
        packet.time_base = Fraction(1, 1000)
        yield start / 1000, 99, packet, stream


def merge_to_mp4(sources, output: Path, check=lambda: None, cues=None):
    """Copy streams into one MP4 without re-encoding.

    sources is a list of (path, "video" or "audio").
    """
    import av

    inputs = []
    try:
        with av.open(str(output), "w", format="mp4") as target:
            streams = []
            for index, (path, kind) in enumerate(sources):
                container = av.open(str(path))
                inputs.append(container)
                found = getattr(container.streams, kind)
                if not found:
                    # A single-file video may simply be silent
                    if kind == "audio" and (path, "video") in sources:
                        continue
                    raise RuntimeError(f"No {kind} stream in the downloaded file")
                source = found[0]
                # opaque=True copies the stream as it is. Without it PyAV asks
                # for an encoder (such as H.264) that Android doesn't include.
                streams.append(
                    (
                        index,
                        container,
                        source,
                        target.add_stream_from_template(source, opaque=True),
                    )
                )

            text_stream = None
            if cues:
                text_stream = target.add_mux_stream("mov_text")
                text_stream.time_base = Fraction(1, 1000)
                text_stream.metadata["language"] = "eng"

            def packets(index, container, source, out_stream):
                for packet in container.demux(source):
                    if packet.dts is None:
                        continue
                    when = float(packet.dts * packet.time_base)
                    yield when, index, packet, out_stream

            # Interleave by timestamp so the file plays smoothly
            inputs_by_time = [packets(*s) for s in streams]
            if text_stream is not None:
                inputs_by_time.append(_subtitle_packets(cues, text_stream))
            merged = heapq.merge(*inputs_by_time, key=lambda item: item[:2])
            for count, (_, _, packet, out_stream) in enumerate(merged):
                if count % 200 == 0:
                    check()
                packet.stream = out_stream
                target.mux(packet)
    finally:
        for container in inputs:
            container.close()


def pick_subtitle(info: dict):
    """Manual English subtitles first, then original automatic captions."""
    manual = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    candidates = [
        (lang, manual[lang])
        for lang in manual
        if lang == "en" or lang.startswith("en-")
    ] + [(lang, auto[lang]) for lang in ("en-orig", "en") if lang in auto]
    for lang, formats in candidates:
        automatic = lang not in manual
        for ext in ("srt", "vtt"):
            for item in formats:
                url = item.get("url") or ""
                if (
                    item.get("ext") == ext
                    and url
                    and "tlang=" not in url
                    and not str(item.get("protocol", "")).startswith("m3u8")
                ):
                    return {**item, "automatic": automatic}
    return None


def copy_to_unique(source: Path, folder: Path, stem: str, ext: str) -> Path:
    """Copy without ever overwriting an existing file."""
    for number in range(1, 1000):
        suffix = "" if number == 1 else f" ({number})"
        target = folder / f"{stem}{suffix}.{ext}"
        try:
            handle = open(target, "xb")
        except FileExistsError:
            continue
        except PermissionError:
            # Android can hide a file left by an earlier install of the app
            if number >= 20:
                raise
            continue
        try:
            with handle, open(source, "rb") as reader:
                shutil.copyfileobj(reader, handle, 1024 * 1024)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return target
    raise OSError("Too many files with the same name")


class DownloadTask(threading.Thread):
    """Runs one download. The UI reads the public attributes."""

    def __init__(self, url: str, quality: str, folder: Path, format_spec: str = ""):
        super().__init__(daemon=True)
        self.url = url
        self.quality = quality  # a QUALITIES name, or "Custom" with a format_spec
        self.folder = folder
        self.format_spec = format_spec  # e.g. "137+140", picked by the user

        self.state = "running"  # running, done, failed, cancelled
        self.stage = "Fetching video info"
        self.detail = ""
        self.title = ""
        self.progress = None  # 0.0 - 1.0, None = unknown
        self.result = None
        self.error = ""
        self.note = ""
        self.resolution = ""  # what is really being downloaded, e.g. "720p"

        self._running = threading.Event()
        self._running.set()
        self._cancel = threading.Event()
        self._failed = threading.Event()  # one of the parallel downloads failed

        base = os.environ.get("FLET_APP_STORAGE_TEMP") or tempfile.gettempdir()
        key = hashlib.sha1(f"{url}|{quality}|{format_spec}".encode()).hexdigest()[:12]
        self.temp = Path(base) / f"ytdl-{key}"

    @property
    def quality_label(self) -> str:
        if self.quality == "Custom":
            return f"Custom · {self.resolution}" if self.resolution else "Custom"
        if not self.resolution or self.quality == "Audio":
            return self.quality
        if self.quality == "Best":
            return f"Best · {self.resolution}"
        if self.quality == self.resolution:
            return self.quality
        return f"{self.quality} · got {self.resolution}"

    @property
    def cancelling(self) -> bool:
        return self._cancel.is_set()

    @property
    def paused(self) -> bool:
        return not self._running.is_set()

    def toggle_pause(self):
        if self.paused:
            self._running.set()
        else:
            self._running.clear()

    def cancel(self):
        self._cancel.set()
        self._running.set()

    def check(self):
        self._running.wait()
        if self._cancel.is_set():
            raise DownloadCancelled()

    def options(self) -> dict:
        resolution = QUALITIES.get(self.quality)
        sort = [
            f"res:{resolution}" if resolution else "res",
            "vcodec:h264",
            "acodec:aac",
            "proto:https",
        ]
        return {
            "format": self.format_spec
            or ("ba[ext=m4a]/ba/b" if self.quality == "Audio" else "bv+ba/b/bv/ba"),
            "format_sort": sort,
            "noplaylist": True,
            "extract_flat": "in_playlist",
            "continuedl": True,
            "concurrent_fragment_downloads": 4,  # speeds up streamed (HLS/DASH) files
            "retries": 10,
            "fragment_retries": 10,
            "skip_unavailable_fragments": False,
            "socket_timeout": 30,
            "sleep_interval_requests": 0.75,
            # Android has no JavaScript runtime. Disable it on the PC too,
            # so testing there behaves like the phone.
            "js_runtimes": {},
            "logger": QuietLogger(),
            "noprogress": True,
        }

    def run(self):
        try:
            self._download()
            self.state = "done"
            shutil.rmtree(self.temp, ignore_errors=True)
        except Exception as exc:
            if self._cancel.is_set():
                self.state = "cancelled"
                shutil.rmtree(self.temp, ignore_errors=True)
            else:
                # Keep partial files so a retry can resume
                print(f"Download error: {exc!r}")
                self.error = simple_error(str(exc))
                self.state = "failed"

    def _download(self):
        import yt_dlp

        with yt_dlp.YoutubeDL(self.options()) as ydl:
            self.check()
            info = ydl.extract_info(self.url, download=False)
            self.check()
            self.process(ydl, info)

    def process(self, ydl, info: dict):
        import yt_dlp
        from yt_dlp.utils import sanitize_filename

        if info.get("_type") == "playlist":
            raise RuntimeError("Playlists aren't supported. Paste a single video link.")
        if info.get("is_live"):
            raise RuntimeError("This is live")

        self.title = info.get("title") or "video"
        self.temp.mkdir(parents=True, exist_ok=True)
        parts = info.get("requested_formats") or [info]
        for part in parts:
            edges = [e for e in (part.get("width"), part.get("height")) if e]
            if edges and part.get("vcodec") != "none":
                # The short edge names the quality, also for vertical videos
                self.resolution = f"{min(edges)}p"
        sizes = [p.get("filesize") or p.get("filesize_approx") or 0 for p in parts]
        total = sum(sizes) if all(sizes) else 0
        lock = threading.Lock()
        done_bytes, totals, speeds = {}, {}, {}

        def report():
            """Combine the progress of every part. Call with the lock held."""
            have = sum(done_bytes.values())
            if total:
                whole = total
                self.progress = min(have / whole, 1.0)
            elif len(totals) == len(parts):
                whole = sum(totals.values())
                self.progress = min(have / whole, 1.0) if whole else None
            else:
                whole = 0
                self.progress = None
            speed = sum(speeds.values())
            eta = (max(whole - have, 0) / speed) if speed and whole else None
            text = format_bytes(have) + (f" / {format_bytes(whole)}" if whole else "")
            if speed:
                text += f"  •  {format_bytes(speed)}/s"
            self.detail = f"{text}  •  {format_seconds(eta)} left"

        def make_hook(index):
            def hook(data):
                self.check()
                if self._failed.is_set():
                    raise DownloadCancelled()
                have = data.get("downloaded_bytes") or 0
                part_total = (
                    data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                )
                if data.get("status") == "finished":
                    have = have or part_total
                with lock:
                    done_bytes[index] = have
                    if part_total:
                        totals[index] = part_total
                    speeds[index] = (
                        data.get("speed") or 0
                        if data.get("status") == "downloading"
                        else 0
                    )
                    report()

            return hook

        kinds = {"audio" if p.get("vcodec") == "none" else "video" for p in parts}
        self.stage = (
            "Downloading video + audio"
            if len(kinds) == 2
            else "Downloading audio" if kinds == {"audio"} else "Downloading video"
        )
        files = [None] * len(parts)
        errors = []

        def fetch(index, part):
            try:
                self.check()
                path = (
                    self.temp
                    / f"part{index}-{part.get('format_id', 'x')}.{part['ext']}"
                )
                part_info = {**info, **part}
                part_info.pop("requested_formats", None)
                if path.exists():  # finished by an earlier try
                    with lock:
                        done_bytes[index] = totals[index] = path.stat().st_size
                        report()
                else:
                    options = self.options()
                    options["progress_hooks"] = [make_hook(index)]
                    with yt_dlp.YoutubeDL(options) as worker:
                        success, _ = worker.dl(str(path), part_info)
                    if not success:
                        raise RuntimeError("Connection lost while downloading")
                files[index] = (path, part)
            except BaseException as exc:
                errors.append(exc)
                self._failed.set()  # tells the other part to stop

        # Video and audio download at the same time
        workers = [
            threading.Thread(target=fetch, args=item, daemon=True)
            for item in enumerate(parts)
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        if errors:
            real = [e for e in errors if not isinstance(e, DownloadCancelled)]
            raise (real or errors)[0]

        subtitle = None
        if self.quality != "Audio":
            subtitle = self._fetch_subtitle(ydl, info)

        self.check()
        self.stage = "Finishing file"
        self.detail = "Please wait"
        self.progress = None
        output = self.temp / "merged.mp4"
        path, part = files[0]
        is_hls = str(part.get("protocol", "")).startswith("m3u8")
        sidecar = None

        if self.quality == "Audio":
            audio_file = (
                part.get("vcodec") == "none" or part.get("ext") in AUDIO_EXTENSIONS
            )
            if audio_file and not is_hls:
                output, ext = path, part["ext"]
            else:
                merge_to_mp4([(path, "audio")], output, self.check)
                ext = "m4a"
        else:
            if len(files) == 2:
                sources = [(files[0][0], "video"), (files[1][0], "audio")]
            else:
                sources = [
                    (path, kind)
                    for kind, codec in (("video", "vcodec"), ("audio", "acodec"))
                    if part.get(codec) != "none"
                ]
                if part.get("ext") in AUDIO_EXTENSIONS and not is_hls:
                    subtitle = None  # an audio-only link, keep it as it is
            ext = "mp4"
            embedded = False
            if subtitle:
                try:
                    self.stage = "Adding subtitles"
                    merge_to_mp4(sources, output, self.check, subtitle[1])
                    embedded = True
                    self.note = "English subtitles added"
                except DownloadCancelled:
                    raise
                except Exception as exc:
                    print(f"Could not embed subtitles: {exc!r}")
                    sidecar = subtitle[0]
            else:
                self.note = "No English subtitles available"
            if not embedded:
                if len(files) == 2 or is_hls:
                    merge_to_mp4(sources, output, self.check)
                else:
                    output, ext = path, part["ext"]

        self.check()
        stem = sanitize_filename(self.title).strip(". ") or "video"
        # Android limits file names to 255 bytes
        stem = stem.encode()[:150].decode(errors="ignore").strip() or "video"
        self.result = copy_to_unique(output, self.folder, stem, ext)
        if sidecar:
            try:
                copy_to_unique(
                    sidecar, self.folder, self.result.stem, sidecar.suffix[1:]
                )
                self.note = "Subtitles saved as a separate file"
            except OSError as exc:
                print(f"Subtitle skipped: {exc}")
        self.detail = format_bytes(self.result.stat().st_size)
        self.progress = 1.0

    def _fetch_subtitle(self, ydl, info: dict):
        """Return (file, cues) or None. Never fails the download."""
        item = pick_subtitle(info)
        if not item:
            return None
        try:
            self.stage = "Downloading subtitles"
            path = self.temp / f"subtitle.{item['ext']}"
            with ydl.urlopen(item["url"]) as response:
                path.write_bytes(response.read())
            cues = parse_subtitles(
                path.read_text(encoding="utf-8", errors="replace"),
                rolling=item["automatic"] and item["ext"] == "vtt",
            )
            return (path, cues) if cues else None
        except Exception as exc:
            print(f"Subtitle skipped: {exc}")
            return None
