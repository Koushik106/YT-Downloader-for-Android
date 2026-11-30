"""Receives links shared from other apps (Android only)."""


def create_share_receiver(is_android: bool):
    if not is_android:
        return None
    try:
        from flet_share_link import ShareReceiver

        return ShareReceiver()
    except Exception as exc:
        print(f"Sharing unavailable: {exc}")
        return None
