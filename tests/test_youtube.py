"""YouTube link handling and the explicit import retry. No browser or network."""
import pytest
from PySide6.QtWidgets import QApplication

from app import main as ui
from app.batch import candidates
from app.core import links
from app.link_input import copied_video
from app.sites import normalize, youtube_video

WATCH = "https://www.youtube.com/watch?v=1234567890a"


@pytest.mark.parametrize("url", [
    "youtube.com/watch?v=1234567890a&pp=tracking",
    "www.youtube.com/watch?list=abc&v=1234567890a",
    "https://m.youtube.com/watch?v=1234567890a&t=33",
    "youtu.be/1234567890a?si=test",
    "https://www.youtube.com/shorts/1234567890a?feature=share",
    "youtube.com/embed/1234567890a",
])
def test_watch_variants(url):
    assert normalize(links(url)[0]) == WATCH
    assert copied_video(url, {}) is None
    assert copied_video(url, {"YouTube": b"fixture"}) == WATCH
    assert candidates(url + "\n" + WATCH)[1:] == (0, 1)


@pytest.mark.parametrize("bad", [
    "notyoutube.com/watch?v=1234567890a",
    "youtube.com.evil.invalid/watch?v=1234567890a",
    "https://youtube.com/playlist?list=abc",
    "https://youtube.com/watch?v=1234567890a&v=abcdefghijk",
    "https://youtu.be/1234567890a/nested",
    "https://youtube.com/watch?v=short",
    "https://youtube.com@evil.test/watch?v=1234567890a",
])
def test_no_automatic_submission(bad):
    assert not youtube_video(bad)
    assert not copied_video(bad, {"YouTube": b"fixture"})
    if not bad.startswith("https:"):
        assert not links(bad)


def test_cancel_and_edit_prevent_stale_retry(monkeypatch):
    app = QApplication.instance() or QApplication([])
    w = ui.Window()
    monkeypatch.setattr(ui.Process, "start", lambda *args: None)
    monkeypatch.setattr(ui, "choose_cookie_file", lambda parent, site: (site, None, False))
    opened = []
    monkeypatch.setattr(ui.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    monkeypatch.setattr(w, "message", lambda *args: None)
    try:
        w.input.setPlainText(WATCH)
        w.parse()
        w.parse_line("ERROR: [youtube] Sign in to confirm you’re not a bot")
        w.parse_done(1, False)
        w.open_post.click()
        assert opened == [WATCH]
        w.session_hint.click()
        assert w.parser is None and not w.sessions and w.pending_verification == WATCH
        w.input.setPlainText("https://vimeo.com/123")
        assert not w.pending_verification and w.session_hint.isHidden()
        from app import verification
        visits = []
        monkeypatch.setattr(verification, "verify_site", lambda parent, site, video: visits.append((site, video)))
        w.sign_buttons["YouTube"].click()
        assert opened == [WATCH] and visits == [("YouTube", None)]
        assert not w.sessions
    finally:
        w.version_process.shutdown()
        w.close()
        app.processEvents()


def test_isolated_login_boundaries(monkeypatch):
    from app import verification
    from PySide6.QtCore import QUrl, QEvent
    from PySide6.QtNetwork import QNetworkCookie
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(verification.VerificationDialog, "open_home", lambda d: d.loading())
    d = verification.VerificationDialog(None, "YouTube")
    page = d.page
    assert d.profile.isOffTheRecord()
    google = QUrl("https://accounts.google.com/ServiceLogin")
    monkeypatch.setattr(page, "url", lambda: google)
    assert page.acceptNavigationRequest(google, None, True)
    for url in ("http://accounts.google.com/", "https://accounts.google.com.evil.test/",
                "https://accounts.google.com:8443/", "https://other.google.com/", "https://example.org/"):
        assert not page.acceptNavigationRequest(QUrl(url), None, True)
    d.finished_loading(True)
    assert not d.confirm.isEnabled() and "accounts.google.com" in d.origin.text()
    for host in (".google.com", "accounts.google.com", ".youtu.be", "accounts.youtube.com", ".youtube.com"):
        cookie = QNetworkCookie(b"fixture", b"fake")
        cookie.setDomain(host)
        cookie.setPath("/")
        d.receive(cookie)
    assert len(d.rows) == 1
    d.collect()
    assert not d.data
    monkeypatch.setattr(page, "url", lambda: QUrl("https://www.youtube.com/"))
    d.finished_loading(True)
    assert d.confirm.isEnabled()
    d.collect()
    assert b".youtube.com" in d.data and b"google.com" not in d.data
    d.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_login_and_retry(monkeypatch):
    from app import verification
    app = QApplication.instance() or QApplication([])
    w = ui.Window()
    monkeypatch.setattr(ui.Process, "start", lambda *args: None)
    w.input.setPlainText(WATCH)
    w.parse()
    w.parse_line("ERROR: Sign in to confirm")
    w.parse_done(1, False)
    assert not w.web_hint.isHidden()
    calls = []
    def verify(parent, site, video):
        calls.append((site, video))
        return b"synthetic", None, False
    monkeypatch.setattr(verification, "verify_site", verify)
    w.web_hint.click()
    assert calls == [("YouTube", WATCH)] and w.parser.cookies == b"synthetic"
    w.parse_done(1, True)
    w.version_process.shutdown()
    w.close()
    app.processEvents()
