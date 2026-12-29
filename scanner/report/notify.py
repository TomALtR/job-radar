"""Windows Toast notification helper."""
from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger("scanner.notify")


def send_windows_notification(
    title: str,
    message: str,
    on_click_path: str | Path | None = None
) -> bool:
    """Show native Windows notification. Clicking opens the file (e.g. latest.html)."""
    try:
        from winotify import Notification, audio

        toast = Notification(
            app_id="Job Scanner",
            title=title,
            msg=message,
            duration="short"
        )
        toast.set_audio(audio.Default, loop=False)
        if on_click_path and Path(on_click_path).exists():
            toast.add_actions(label="Open Report", launch=str(Path(on_click_path).resolve()))

        toast.show()
        return True
    except Exception as e:
        log.warning("Could not send Windows notification: %s", e)
        return False
