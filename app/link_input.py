"""Explicit paste and one foreground clipboard check for signed-in video sites."""
import ctypes
import sys
from urllib.parse import urlsplit

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import QApplication, QPlainTextEdit

from app.core import links, bili_video_url
from app.sites import site_for, normalize, douyin_link, kuaishou_link, youtube_video


def clipboard_sequence():
    if sys.platform == "win32":
        return ctypes.windll.user32.GetClipboardSequenceNumber()
    return 0


def copied_video(text, sessions):
    urls = links(text)
    if len(urls) != 1:
        return None
    url = urls[0]
    site = site_for(url)
    if site not in sessions:
        return None
    parsed = urlsplit(url)
    if site == "抖音":
        return url if douyin_link(normalize(url)) else None
    if site == "快手":
        return url if kuaishou_link(url) else None
    if site == "哔哩哔哩":
        return url if bili_video_url(url) else None
    if site == "YouTube":
        return youtube_video(url)
    paths = {"TikTok": ("/@", "/t/"), "小红书": ("/explore/", "/discovery/item/", "/o/"),
             "Instagram": ("/reel/", "/p/"),
             "优酷": ("/v_show/", "/video/"), "Facebook": ("/watch", "/reel/")}
    if site in ("Vimeo", "西瓜视频"):
        return url if parsed.path.rstrip("/").split("/")[-1].isdigit() else None
    return url if parsed.path.startswith(paths.get(site, ())) else None


class LinkInput(QPlainTextEdit):
    submitted = Signal(str)

    def insertFromMimeData(self, data):
        if data.hasText() and links(data.text()):
            self.submitted.emit(data.text())
        else:
            super().insertFromMimeData(data)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers():
            self.submitted.emit(self.toPlainText())
        else:
            super().keyPressEvent(event)


def install(w):
    w.paste_timer = QTimer(w)
    w.paste_timer.setSingleShot(True)
    w.paste_timer.timeout.connect(w.parse_pasted)
    w.input.submitted.connect(w.receive_links)
    w.clip_sequence = clipboard_sequence()
    QApplication.instance().applicationStateChanged.connect(w.application_changed)
