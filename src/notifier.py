"""Android notifications. Every call is safe: a failure never stops a download."""

import time

import flet as ft

PROGRESS_ID = 1
RESULT_ID = 2


class Notifier:
    def __init__(self, enabled: bool):
        self.service = None
        self._foreground = False
        self._last = None
        self._last_time = 0.0
        if not enabled:
            return
        try:
            import flet_notifications as ftn

            self.ftn = ftn
            self.service = ftn.Notifications()
        except Exception as exc:
            print(f"Notifications unavailable: {exc}")

    def _options(self, ongoing: bool, progress=None):
        ftn = self.ftn
        channel = ftn.NotificationChannel(
            id="progress" if ongoing else "result",
            name="Download progress" if ongoing else "Finished downloads",
            importance=(ftn.AndroidImportance.LOW if ongoing
                        else ftn.AndroidImportance.HIGH),
        )
        bar = None
        if ongoing:
            bar = ftn.AndroidProgress(
                value=int((progress or 0) * 100),
                max=100,
                indeterminate=progress is None,
            )
        return ftn.NotificationOptions(android=ftn.AndroidOptions(
            channel=channel, progress=bar, ongoing=ongoing, only_alert_once=True,
        ))

    @staticmethod
    def _text(task):
        state = "Paused" if task.paused else task.stage
        percent = "" if task.progress is None else f" {int(task.progress * 100)}%"
        return task.title or "YT Downloader", f"{state} [{task.quality_label}]{percent}"

    async def start(self, task):
        """Ask permission and start a foreground service for the download."""
        self._last = None
        if not self.service:
            return
        try:
            # Gives up after a few seconds if the prompt is left unanswered
            await self.service.request_permissions()
        except Exception as exc:
            print(f"Notification permission not confirmed: {exc}")
        try:
            await self.service.cancel(RESULT_ID)
            title, body = self._text(task)
            await self.service.start_foreground_service(
                PROGRESS_ID,
                title=title,
                body=body,
                options=self._options(True),
                service_types=[self.ftn.AndroidForegroundServiceType.DATA_SYNC],
            )
            self._foreground = True
        except Exception as exc:
            print(f"Could not start background service: {exc}")

    async def update(self, task):
        if not self.service:
            return
        title, body = self._text(task)
        # Android drops notifications that update too often
        if (title, body) == self._last or time.monotonic() - self._last_time < 1:
            return
        self._last, self._last_time = (title, body), time.monotonic()
        try:
            await self.service.show(
                PROGRESS_ID, title=title, body=body,
                options=self._options(True, task.progress),
            )
        except Exception as exc:
            print(f"Notification update failed: {exc}")

    async def finish(self, task):
        if not self.service:
            return
        try:
            if self._foreground:
                self._foreground = False
                await self.service.stop_foreground_service()
            await self.service.cancel(PROGRESS_ID)
            if task.state == "cancelled":
                return
            done = task.state == "done"
            await self.service.show(
                RESULT_ID,
                title="Download complete" if done else "Download failed",
                body=(f"{task.title} [{task.quality_label}]" if done else task.error),
                options=self._options(False),
            )
        except Exception as exc:
            print(f"Notification failed: {exc}")


async def keep_awake(lock, enabled: bool):
    """Stop the screen sleeping while a download is running."""
    if lock is None:
        return
    try:
        await (lock.enable() if enabled else lock.disable())
    except Exception as exc:
        print(f"Wakelock unavailable: {exc}")


def create_wakelock(enabled: bool):
    return ft.Wakelock() if enabled else None
