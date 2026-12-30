"""Android user interface."""

import asyncio

import flet as ft

from engine import (
    QUALITIES,
    DownloadTask,
    extract_link,
    format_bytes,
    list_formats,
    save_directory,
    simple_error,
)
from notifier import Notifier, create_wakelock, keep_awake
from share import create_share_receiver

RED = "#e53935"
BG = "#121315"
CARD = "#1c1d20"
LINE = "#2a2c30"
MUTED = "#9aa0a8"


def main(page: ft.Page):
    page.title = "YT Downloader"
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = page.dark_theme = ft.Theme(color_scheme_seed=RED)
    page.bgcolor = BG
    page.padding = 0
    page.scroll = ft.ScrollMode.AUTO

    is_android = page.platform == ft.PagePlatform.ANDROID
    task = None
    quality = "720p"
    custom = None  # a format picked in the picker: {"spec", "kind", "label"}
    notifier = Notifier(is_android)
    wakelock = create_wakelock(is_android)
    receiver = create_share_receiver(is_android)
    pending_link = ""  # shared while another download was running

    url_box = ft.TextField(
        hint_text="Paste a video link",
        border_radius=14,
        border_color=LINE,
        filled=True,
        fill_color=CARD,
        focused_border_color=RED,
        keyboard_type=ft.KeyboardType.URL,
        expand=True,
    )

    async def paste(e):
        if url_box.read_only:
            return
        text = await ft.Clipboard().get()
        if text:
            url_box.value = extract_link(text) or text.strip()
            page.update()

    paste_button = ft.IconButton(
        icon=ft.Icons.CONTENT_PASTE, tooltip="Paste", on_click=paste
    )

    chips = ft.Row(wrap=True, spacing=8, run_spacing=8)

    def mark_chips():
        for chip in chips.controls:
            chip.selected = custom is None and chip.data == quality

    def select(e):
        nonlocal quality, custom
        quality = e.control.data
        custom = None
        mark_chips()
        refresh_custom()
        page.update()

    for name in QUALITIES:
        chips.controls.append(
            ft.Chip(
                label=ft.Text(name),
                data=name,
                selected=name == quality,
                selected_color=RED,
                show_checkmark=False,
                on_select=select,
            )
        )

    custom_text = ft.Text(
        size=13, expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS
    )

    def clear_custom(e):
        nonlocal custom
        custom = None
        mark_chips()
        refresh_custom()
        page.update()

    custom_pill = ft.Container(
        visible=False,
        bgcolor="#2b1a1b",
        border=ft.Border.all(1, RED),
        border_radius=12,
        padding=ft.Padding.only(left=14, right=4, top=2, bottom=2),
        content=ft.Row(
            [
                custom_text,
                ft.IconButton(icon=ft.Icons.CLOSE, icon_size=18, on_click=clear_custom),
            ],
            spacing=4,
        ),
    )

    def refresh_custom():
        custom_pill.visible = custom is not None
        if custom:
            custom_text.value = custom["label"]

    picker_button = ft.TextButton(
        content="Choose format", icon=ft.Icons.TUNE, style=ft.ButtonStyle(color=RED)
    )

    title = ft.Text(
        weight=ft.FontWeight.BOLD,
        size=16,
        max_lines=2,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    stage = ft.Text(size=14, color=MUTED)
    bar = ft.ProgressBar(
        value=0, color=RED, bgcolor=LINE, bar_height=6, border_radius=3
    )
    detail = ft.Text(size=13, color=MUTED, selectable=True)
    pause_button = ft.OutlinedButton(content="Pause", icon=ft.Icons.PAUSE, expand=True)
    cancel_button = ft.OutlinedButton(
        content="Cancel", icon=ft.Icons.CLOSE, expand=True
    )
    controls = ft.Row([pause_button, cancel_button], spacing=10)
    panel = ft.Container(
        visible=False,
        bgcolor=CARD,
        border=ft.Border.all(1, LINE),
        border_radius=16,
        padding=16,
        content=ft.Column([title, stage, bar, detail, controls], spacing=10),
    )

    notice = ft.Text(
        visible=False, size=14, color="#ffb4ab", text_align=ft.TextAlign.CENTER
    )

    download_button = ft.FilledButton(
        content="Download",
        icon=ft.Icons.DOWNLOAD,
        height=52,
        bgcolor=RED,
        color="#ffffff",
    )

    def toggle_pause(e):
        if task and task.state == "running":
            task.toggle_pause()
            render()

    def cancel(e):
        if task and task.state == "running":
            task.cancel()
            cancel_button.disabled = pause_button.disabled = True
            render()

    def lock_url(locked: bool):
        url_box.read_only = paste_button.disabled = locked

    def set_busy(busy: bool):
        url_box.read_only = busy
        download_button.disabled = busy
        download_button.opacity = 0.5 if busy else 1
        paste_button.disabled = busy
        picker_button.disabled = busy
        custom_pill.disabled = busy
        chips.disabled = busy
        controls.visible = busy

    def render():
        title.value = task.title
        title.visible = bool(task.title)
        tag = f"[{task.quality_label}]"
        if task.state == "running":
            paused = task.paused
            stage.value = f"{'Paused' if paused else task.stage} {tag}"
            if task.cancelling:
                stage.value = "Cancelling..."
            elif task.progress is not None:
                stage.value += f"  {int(task.progress * 100)}%"
            bar.value = (task.progress or 0) if paused else task.progress
            detail.value = task.detail
            pause_button.content = "Resume" if paused else "Pause"
            pause_button.icon = ft.Icons.PLAY_ARROW if paused else ft.Icons.PAUSE
        else:
            controls.visible = False
            bar.value = 1 if task.state == "done" else 0
            if task.state == "done":
                stage.value = f"Download complete {tag} 100%"
                detail.value = (
                    (
                        f"{task.result.name}\n{task.detail}  •  saved in "
                        f"{task.result.parent.name}\n{task.note}"
                    )
                    .replace("\n\n", "\n")
                    .strip()
                )
            elif task.state == "cancelled":
                stage.value = "Download cancelled"
                detail.value = "Partial files were deleted. Ready for another link."
                url_box.value = ""
            else:
                stage.value = f"Download failed {tag}"
                detail.value = task.error
        page.update()

    def reset_for_next_link():
        nonlocal custom
        custom = None
        mark_chips()
        refresh_custom()
        lock_url(False)
        url_box.value = ""
        title.value = stage.value = detail.value = ""
        bar.value = 0
        panel.visible = False
        page.update()

    def show_notice(text: str):
        notice.value = text
        notice.visible = bool(text)

    def load_link(link: str, keep_panel: bool = False):
        """Put a shared link in the box, ready to download."""
        nonlocal task
        task = None  # stops a pending screen reset from clearing the link
        lock_url(False)
        url_box.value = link
        if not keep_panel:
            panel.visible = False
        show_notice("Link received. Choose a quality, then tap Download.")
        page.update()

    def on_shared(text: str):
        nonlocal pending_link
        link = extract_link(text)
        if not link:
            show_notice("The shared text has no link.")
        elif download_button.disabled:  # a download is running
            pending_link = link
            show_notice("New link received. It will appear after this download.")
        else:
            load_link(link)
            return
        page.update()

    async def watch_shares():
        while True:
            try:
                text = await receiver.take()
                if text:
                    on_shared(text)
            except Exception as exc:
                print(f"Could not read shared link: {exc}")
            await asyncio.sleep(1)

    async def watch(current):
        nonlocal pending_link
        await keep_awake(wakelock, True)
        await notifier.start(current)
        current.start()
        while current.state == "running":
            render()
            await notifier.update(current)
            await asyncio.sleep(0.4)
        await notifier.finish(current)
        await keep_awake(wakelock, False)
        # Unlock only now, so a new download can't overlap the cleanup above
        render()
        set_busy(False)
        if current.state == "done":
            lock_url(True)  # stays locked until the screen resets
        page.update()
        if current.state == "done":
            await asyncio.sleep(4)
            if task is not current:  # something new happened meanwhile
                return
            reset_for_next_link()
        if pending_link and task is current:
            link, pending_link = pending_link, ""
            load_link(link, keep_panel=current.state == "failed")

    def start(e):
        nonlocal task, pending_link, custom
        if download_button.disabled:
            return
        link = extract_link(url_box.value)
        if custom and custom["link"] != link:  # picked for another video
            custom = None
            mark_chips()
            refresh_custom()
        lock_url(False)
        show_notice("")
        panel.visible = True
        if not link:
            title.visible = controls.visible = False
            stage.value = "Paste a full link first"
            detail.value = "It should start with https://"
            bar.value = 0
            page.update()
            return
        try:
            if custom:
                task = DownloadTask(
                    link, custom["quality"], save_directory(is_android), custom["spec"]
                )
            else:
                task = DownloadTask(link, quality, save_directory(is_android))
        except OSError as exc:
            stage.value, detail.value = "Can't save files", str(exc)
            page.update()
            return
        url_box.value = link
        pending_link = ""
        set_busy(True)
        cancel_button.disabled = pause_button.disabled = False
        render()
        page.run_task(watch, task)

    # ---- format picker -------------------------------------------------
    async def open_picker(e):
        nonlocal custom
        if download_button.disabled:
            return
        link = extract_link(url_box.value)
        if not link:
            show_notice("Paste a full link first, then choose a format.")
            page.update()
            return
        show_notice("")
        picker_button.disabled = True
        picker_button.content = "Loading formats..."
        page.update()
        try:
            data = await asyncio.to_thread(list_formats, link)
        except Exception as exc:
            show_notice(simple_error(str(exc)))
            data = None
        picker_button.disabled = False
        picker_button.content = "Choose format"
        if not data:
            page.update()
            return
        rows = data["formats"]
        videos = [r for r in rows if r["kind"] in ("video", "both")]
        audios = [r for r in rows if r["kind"] == "audio"]
        if not rows:
            show_notice("No formats found for this link.")
            page.update()
            return
            # Show only the quality chosen on the main screen
        wanted = QUALITIES[quality]  # None for "Best" and "Audio"
        filter_note = ""
        available = {r["res"] for r in videos if r["res"]}
        if wanted and available:
            lower = [n for n in available if n <= wanted]
            target = max(lower) if lower else min(available)
            videos = [r for r in videos if r["res"] == target]
            if target != wanted:
                filter_note = f"{quality} isn't available. Showing {target}p."
        audio_only = quality == "Audio" and bool(audios)
        by_id = {r["id"]: r for r in rows}
        pick = {"tab": "video", "video": None, "audio": None}
        if custom and custom["link"] == link:  # reopen with the current choice
            for part in custom["spec"].split("+"):
                if part in by_id:
                    pick["video" if by_id[part]["kind"] != "audio" else "audio"] = part
        listing = ft.ListView(expand=True, spacing=2)
        summary = ft.Text(size=13, color=MUTED, expand=True, max_lines=2)
        done_button = ft.FilledButton(content="Done", bgcolor=RED, color="#ffffff")
        tabs = ft.SegmentedButton(
            selected=["audio" if audio_only else "video"],
            visible=not audio_only,
            allow_multiple_selection=False,
            segments=[
                ft.Segment(value="video", label=ft.Text("Video")),
                ft.Segment(value="audio", label=ft.Text("Audio only")),
            ],
        )

        def name_of(r):
            if r["kind"] == "audio":
                bits = [
                    r["acodec"],
                    r["ext"],
                    f"{int(r['rate'])}k" if r["rate"] else "",
                ]
            else:
                res = f"{r['height']}p" if r["height"] else "Video"
                if r["fps"] and r["fps"] > 30:
                    res += str(int(r["fps"]))
                bits = [res, r["vcodec"], r["ext"]]
                if r["kind"] == "both":
                    bits.append("with audio")
            return "  •  ".join(b for b in bits if b)

        def size_of(r):
            return (
                ("~" if r["estimated"] else "") + format_bytes(r["size"])
                if r["size"]
                else "size unknown"
            )

        def choose(key, value):
            def handler(ev):
                pick[key] = None if pick[key] == value else value
                build()

            return handler

        def make_row(r, key):
            on = pick[key] == r["id"]
            return ft.Container(
                on_click=choose(key, r["id"]),
                border_radius=12,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                bgcolor="#2b1a1b" if on else None,
                border=ft.Border.all(1, RED if on else "transparent"),
                content=ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(name_of(r), size=15),
                                ft.Text(size_of(r), size=12, color=MUTED),
                            ],
                            spacing=1,
                            expand=True,
                        ),
                        ft.Icon(
                            ft.Icons.CHECK_CIRCLE if on else ft.Icons.CIRCLE_OUTLINED,
                            color=RED if on else LINE,
                            size=22,
                        ),
                    ]
                ),
            )

        def current_choice():
            """Work out the format string and a short description."""
            v, a = by_id.get(pick["video"]), by_id.get(pick["audio"])
            if v and v["kind"] == "both":
                return v["id"], "Custom", [v]
            if v:
                return (
                    (f"{v['id']}+{a['id']}" if a else f"{v['id']}+ba"),
                    "Custom",
                    [v] + ([a] if a else []),
                )
            if a:
                return a["id"], "Audio", [a]
            return None, None, []

        def build():
            tab = tabs.selected[0] if tabs.selected else "video"
            listing.controls = (
                [make_row(r, "video") for r in videos]
                if tab == "video"
                else [make_row(r, "audio") for r in audios]
            )
            if tab == "video" and not videos:
                listing.controls = [ft.Text("No video formats", color=MUTED)]
            spec, _, chosen = current_choice()
            if spec:
                size = sum(r["size"] for r in chosen)
                has_audio = any(r["kind"] != "video" for r in chosen)
                text = " + ".join(
                    name_of(r).split("  •  ")[0] if r["kind"] != "audio" else name_of(r)
                    for r in chosen
                )
                if not has_audio:
                    text += " + best audio"
                summary.value = (
                    f"{text}\n{'~' + format_bytes(size) if size else 'size unknown'}"
                )
            else:
                summary.value = "Tap a format to select it"
            done_button.disabled = spec is None
            done_button.opacity = 0.4 if spec is None else 1
            page.update()

        def on_tab(ev):
            build()

        def finish(ev):
            nonlocal custom
            spec, kind, chosen = current_choice()
            if not spec:
                return
            v = next((r for r in chosen if r["kind"] != "audio"), None)
            label = (f"{v['height']}p " if v and v["height"] else "") + " + ".join(
                r["vcodec"] or r["acodec"] for r in chosen if r["vcodec"] or r["acodec"]
            )
            if not v:
                label = "Audio  " + chosen[0]["acodec"]
            size = sum(r["size"] for r in chosen)
            custom = {
                "spec": spec,
                "quality": kind,
                "link": link,
                "label": f"{label}   {'~' + format_bytes(size) if size else ''}".strip(),
            }
            mark_chips()
            refresh_custom()
            page.pop_dialog()
            page.update()

        tabs.on_change = on_tab
        done_button.on_click = finish
        sheet = ft.BottomSheet(
            bgcolor=CARD,
            show_drag_handle=True,
            scrollable=False,
            content=ft.Container(
                height=min((page.height or 800) * 0.82, 680),
                padding=ft.Padding.only(left=16, right=16, bottom=28),
                content=ft.Column(
                    [
                        ft.Text(
                            data["title"],
                            weight=ft.FontWeight.BOLD,
                            size=16,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Text(
                            filter_note, size=13, color=MUTED, visible=bool(filter_note)
                        ),
                        ft.Row([tabs], alignment=ft.MainAxisAlignment.CENTER),
                        listing,
                        ft.Row(
                            [summary, done_button],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    spacing=10,
                ),
            ),
        )
        page.show_dialog(sheet)
        build()

    picker_button.on_click = open_picker
    download_button.on_click = start
    url_box.on_submit = start
    pause_button.on_click = toggle_pause
    cancel_button.on_click = cancel

    header = ft.Row(
        [
            ft.Icon(ft.Icons.DOWNLOAD_FOR_OFFLINE, color=RED, size=30),
            ft.Text("YT Downloader", size=22, weight=ft.FontWeight.BOLD),
        ],
        spacing=10,
    )

    page.add(
        ft.SafeArea(
            content=ft.Container(
                padding=20,
                content=ft.Column(
                    [
                        header,
                        ft.Row([url_box, paste_button]),
                        ft.Row(
                            [ft.Text("Quality", color=MUTED), picker_button],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        chips,
                        custom_pill,
                        notice,
                        download_button,
                        panel,
                    ],
                    spacing=14,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
            )
        )
    )

    if receiver:
        page.run_task(watch_shares)


ft.run(main)
