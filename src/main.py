"""Android user interface."""

import asyncio

import flet as ft

from engine import QUALITIES, DownloadTask, extract_link, save_directory
from notifier import Notifier, create_wakelock, keep_awake
from share import create_share_receiver

RED = "#e53935"
BG = "#121315"
CARD = "#1f2023"
MUTED = "#a0a4ab"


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
    notifier = Notifier(is_android)
    wakelock = create_wakelock(is_android)
    receiver = create_share_receiver(is_android)
    pending_link = ""  # shared while another download was running

    url_box = ft.TextField(
        hint_text="Paste a video link",
        border_radius=14,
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

    def select(e):
        nonlocal quality
        quality = e.control.data
        for chip in chips.controls:
            chip.selected = chip.data == quality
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

    title = ft.Text(weight=ft.FontWeight.BOLD, size=16, max_lines=2,
                    overflow=ft.TextOverflow.ELLIPSIS)
    stage = ft.Text(size=15)
    bar = ft.ProgressBar(value=0, color=RED, bar_height=10, border_radius=5)
    detail = ft.Text(size=13, color=MUTED, selectable=True)
    pause_button = ft.OutlinedButton(content="Pause", icon=ft.Icons.PAUSE, expand=True)
    cancel_button = ft.OutlinedButton(content="Cancel", icon=ft.Icons.CLOSE, expand=True)
    controls = ft.Row([pause_button, cancel_button], spacing=10)
    panel = ft.Container(
        visible=False,
        bgcolor=CARD,
        border_radius=16,
        padding=16,
        content=ft.Column([title, stage, bar, detail, controls], spacing=10),
    )

    notice = ft.Text(visible=False, size=14, color="#ffb4ab",
                     text_align=ft.TextAlign.CENTER)

    download_button = ft.FilledButton(
        content="Download",
        icon=ft.Icons.DOWNLOAD,
        height=54,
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
                detail.value = (f"File size: {task.detail}\n{task.note}\n"
                                f"Saved to {task.result}\n"
                                "Getting ready for the next link...").replace("\n\n", "\n")
            elif task.state == "cancelled":
                stage.value = "Download cancelled"
                detail.value = "Partial files were deleted. Ready for another link."
                url_box.value = ""
            else:
                stage.value = f"Download failed {tag}"
                detail.value = task.error
        page.update()

    def reset_for_next_link():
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
        nonlocal task, pending_link
        if download_button.disabled:
            return
        link = extract_link(url_box.value)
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

    download_button.on_click = start
    url_box.on_submit = start
    pause_button.on_click = toggle_pause
    cancel_button.on_click = cancel

    header = ft.Row(
        [
            ft.Icon(ft.Icons.DOWNLOAD_FOR_OFFLINE, color=RED, size=34),
            ft.Text("YT Downloader", size=24, weight=ft.FontWeight.BOLD),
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
                        ft.Text("Download video or audio from a link", color=MUTED),
                        ft.Row([url_box, paste_button]),
                        ft.Text("Quality", weight=ft.FontWeight.BOLD),
                        chips,
                        notice,
                        download_button,
                        panel,
                    ],
                    spacing=16,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
            )
        )
    )

    if receiver:
        page.run_task(watch_shares)


ft.run(main)
