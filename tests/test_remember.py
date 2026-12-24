"""Synthetic login and cached media only. No user profile, browser or network access."""
import sys
import time

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app import main, remember, verification
from app.public_post import public_info

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
TOKEN = b"example-LOGIN-only-for-tests"


def cookies(domain="vimeo.com", expires=0):
    return f"# Netscape HTTP Cookie File\n#HttpOnly_.{domain}\tTRUE\t/\tTRUE\t{expires}\ttest\t".encode() + TOKEN + b"\n"


@pytest.fixture
def windows(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA", tmp_path)
    app = QApplication.instance() or QApplication([])
    windows = []

    def create():
        w = main.Window()
        w.version_process.shutdown()
        windows.append(w)
        return w

    yield create
    for w in windows:
        w.close()
        w.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_saved_opt_in_then_restart_and_forget(tmp_path, windows, monkeypatch):
    w = windows()
    w.apply_session("Vimeo", cookies())
    assert not remember.path(tmp_path, "Vimeo").exists()
    w.remember_boxes["Vimeo"].click()
    assert TOKEN not in remember.path(tmp_path, "Vimeo").read_bytes()
    monkeypatch.setattr(verification, "verify_site", lambda *args: (cookies("douyin.com"), None, True))
    w.change_session("抖音", web=True)
    assert w.remember_boxes["抖音"].isChecked()
    w.close()
    assert not w.sessions
    assert TOKEN not in (tmp_path / "settings.json").read_bytes()
    w = windows()
    assert w.sessions == {"Vimeo": cookies(), "抖音": cookies("douyin.com")}
    assert w.douyin_profile.isOffTheRecord()
    # A profile only delivers queued cookies after a page starts loading.
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineUrlRequestInterceptor

    class Offline(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, request):
            if request.requestUrl().scheme() in ("http", "https"):
                request.block(True)

    offline = Offline(w.douyin_profile)
    w.douyin_profile.setUrlRequestInterceptor(offline)
    loop, seen = QEventLoop(), []
    def received(cookie):
        if bytes(cookie.name()) == b"test" and bytes(cookie.value()) == TOKEN:
            seen.append(cookie.isHttpOnly())
            loop.quit()
    w.douyin_profile.cookieStore().cookieAdded.connect(received)
    page = QWebEnginePage(w.douyin_profile, w)
    page.setHtml("<p>offline</p>", QUrl("https://www.douyin.com/"))
    QTimer.singleShot(6000, loop, loop.quit)
    loop.exec()
    page.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert seen and all(seen)
    assert w.remember_boxes["Vimeo"].isChecked()
    w.remember_boxes["Vimeo"].click()
    assert w.sessions["Vimeo"] == cookies()
    assert not remember.path(tmp_path, "Vimeo").exists()
    w.close()
    w = windows()
    assert set(w.sessions) == {"抖音"}
    w.clear_session.click()
    assert not w.sessions and not list((tmp_path / "logins").iterdir())


def test_invalid_saved_entry_fails_closed(tmp_path, windows):
    remember.save(tmp_path, "Vimeo", cookies())
    target = remember.path(tmp_path, "抖音")
    target.write_bytes(remember.path(tmp_path, "Vimeo").read_bytes())
    with pytest.raises(OSError):
        remember.load(tmp_path, "抖音")
    expired = remember._protect("Vimeo", cookies(expires=100))
    remember.path(tmp_path, "Vimeo").write_bytes(expired)
    w = windows()
    assert not w.sessions and w.clear_session.isEnabled()
    w.change_session("抖音", clear=True)
    assert not target.exists()
    w.clear_session.click()
    assert not list((tmp_path / "logins").iterdir())


def test_login_replacement_cancel_failure_and_temporary(tmp_path, windows, monkeypatch):
    w = windows()
    w.apply_session("Vimeo", cookies(), keep=True)
    monkeypatch.setattr(verification, "verify_site", lambda *args: None)
    w.change_session("Vimeo", web=True)
    assert remember.load(tmp_path, "Vimeo") == cookies()

    def fail(*args):
        raise OSError

    monkeypatch.setattr(remember, "save", fail)
    monkeypatch.setattr(w, "message", lambda *args: None)
    assert not w.apply_session("Vimeo", cookies().replace(TOKEN, b"new"), keep=True)
    assert w.sessions["Vimeo"] == remember.load(tmp_path, "Vimeo") == cookies()
    w.apply_session("Vimeo", cookies().replace(TOKEN, b"new"))
    assert not remember.path(tmp_path, "Vimeo").exists()


def test_repeated_paste_cache_expires_and_is_scoped(windows, monkeypatch):
    w = windows()
    post = "https://www.douyin.com/video/1234567890123456789"
    data = {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 720, "height": 1280},
                        {"codec_type": "audio", "codec_name": "aac"}], "format": {"duration": "6.5"}}
    info = public_info(post, "sample", "https://v-test.zjcdn.com/demo", data, 2000)
    w.recent_post = time.monotonic() + 60, info
    calls = []
    monkeypatch.setattr(w, "parse_public_post", calls.append)
    w.input.setPlainText("https://www.douyin.com/jingxuan?modal_id=1234567890123456789")
    w.parse_pasted()
    assert w.info and not calls and not w.tasks
    w.parse()
    assert calls == [post]
    w.input.setPlainText(post + "1")
    w.parse_pasted()
    assert calls[-1] == post + "1"
    w.input.setPlainText(post)
    w.recent_post = time.monotonic() - 1, info
    w.parse_pasted()
    assert calls[-1] == post and len(calls) == 3
    w.expire_post()
    assert not w.recent_post
    w.recent_post = time.monotonic() + 60, info
    w.apply_session("抖音", None)
    assert not w.recent_post
