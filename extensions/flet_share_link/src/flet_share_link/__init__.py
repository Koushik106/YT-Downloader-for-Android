import flet as ft

__all__ = ["ShareReceiver"]


@ft.control("ShareReceiver")
class ShareReceiver(ft.Service):
    """Hands over text that another app shared with this one."""

    async def take(self):
        """Return the newest shared text once, or None."""
        return await self._invoke_method("take")
