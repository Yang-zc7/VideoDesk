"""Offline checks. Only synthetic session data inside an isolated Qt profile."""
import pytest
from PySide6.QtCore import QEvent, QEventLoop, QTimer, QUrl
from PySide6.QtNetwork import QNetworkCookie
from PySide6.QtWidgets import QApplication

from app import main as ui, verification
from app.sites import SITES, site_for


@pytest.mark.parametrize("site", SITES)
def test_verification_home(site):
    assert site_for(verification.home(site)) == site


@pytest.fixture
def dialog(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(verification.VerificationDialog, "open_home", lambda w: w.loading())
    w = verification.VerificationDialog(None, "Vimeo")
    monkeypatch.setattr(w.page, "url", lambda: QUrl("https://vimeo.com/"))
    yield w
    if not w.result():
        w.reject()
    w.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def cookie(host=".vimeo.com", value=b"fixture"):
    item = QNetworkCookie(b"test", value)
    item.setDomain(host)
    item.setPath("/")
    item.setSecure(True)
    item.setHttpOnly(True)
    return item


def test_profile_consent_and_cookie_delivery(dialog):
    w = dialog
    assert w.profile.isOffTheRecord()
    assert not w.confirm.isEnabled()
    w.finished_loading(True)
    loop = QEventLoop()
    timer = QTimer(w)
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    w.store.cookieAdded.connect(loop.quit)
    w.show()
    w.store.setCookie(cookie(), w.page.url())
    timer.start(8000)
    loop.exec()
    timer.stop()
    assert w.rows and w.data is None
    w.receive(cookie(".youtube.com", b"other"))
    w.receive(cookie(".vimeo.com.evil.org", b"wrong"))
    assert len(w.rows) == 1
    w.confirm.click()
    assert w.result() and not w.rows
    assert w.data == b"# Netscape HTTP Cookie File\n#HttpOnly_.vimeo.com\tTRUE\t/\tTRUE\t0\ttest\tfixture\n"


def test_cancel_remove_and_bad_navigation(dialog):
    w = dialog
    w.finished_loading(True)
    w.receive(cookie())
    w.remove_cookie(cookie())
    w.confirm.click()
    assert not w.rows and not w.data and w.confirm.isEnabled()
    for url in ("https://fakevimeo.com/", "https://youtube.com/", "http://vimeo.com/",
                "file:///example", "https://vimeo.com.evil.org/"):
        assert not w.page.acceptNavigationRequest(QUrl(url), None, True)
    assert w.page.acceptNavigationRequest(w.page.url(), None, True)
    w.receive(cookie())
    w.finished_loading(False)
    w.confirm.click()
    assert not w.confirm.isEnabled() and w.data is None


def test_web_retry_cancel_and_switch(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    old = b"previous"
    new = b"new"
    window.apply_session("Vimeo", old)
    monkeypatch.setattr(ui.Process, "start", lambda *a, **k: None)
    window.input.setPlainText("https://www.tiktok.com/@example/video/1234567890123456789")
    window.parse()
    window.parse_line("ERROR: Sign in to confirm")
    window.parse_done(1, False)
    assert not window.web_hint.isHidden()
    monkeypatch.setattr(verification, "verify_site", lambda *a: None)
    window.web_hint.click()
    assert window.session_site == "Vimeo" and window.session_data == old
    assert window.parser is None
    monkeypatch.setattr(verification, "verify_site", lambda *a: new)
    window.web_hint.click()
    assert window.session_site == "TikTok" and window.parser.cookies == new
    assert window.session_for("https://vimeo.com/123") == old
    window.parse_line("ERROR: Timeout")
    window.parse_done(1, False)
    assert window.web_hint.isHidden()
    window.version_process.shutdown()
    window.close()
    app.processEvents()
    assert window.session_data is None

def test_interactive_document_before_load_finishes(dialog):
    w = dialog
    w.progress(90)
    previous = w.generation
    w.loading()
    w.receive(cookie())
    w.document_ready(previous, "https://vimeo.com")
    w.document_ready(w.generation, "https://vimeo.com.evil.org")
    assert not w.confirm.isEnabled()
    w.document_ready(w.generation, "https://vimeo.com")
    w.progress(90)
    assert w.confirm.isEnabled() and w.data is None
    assert "90%" not in w.note.text()
    w.confirm.click()
    assert w.result() and b"fixture" in w.data


def test_document_callback_after_failed_load(dialog):
    seq = dialog.generation
    dialog.finished_loading(False)
    dialog.document_ready(seq, "https://vimeo.com")
    assert not dialog.confirm.isEnabled()


@pytest.mark.parametrize("detail", ["HTTP Error 403", "HTTP Error 429", "HTTP Error 404", "timed out"])
def test_douyin_reason_survives_cookie_hint(detail, monkeypatch):
    # Force the legacy extractor to exercise its diagnostics independently.
    monkeypatch.setattr(ui, "douyin_link", lambda _: False)
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    monkeypatch.setattr(ui.Process, "start", lambda *a, **k: None)
    window.input.setPlainText("https://www.douyin.com/?modal_id=6961737630602652936")
    window.apply_session("抖音", b"synthetic")
    window.parse()
    assert window.parser.cookies == b"synthetic"
    window.parse_line("WARNING: [Douyin] Failed to download web detail JSON: " + detail + " PRIVATE")
    window.parse_line("ERROR: [Douyin] Fresh cookies (not necessarily logged in) are needed")
    window.parse_done(1, False)
    message = window.notice.text()
    assert "本次已传入抖音 Cookie" in message and "过期" not in message
    assert ("超时" if detail == "timed out" else detail[-3:]) in message
    assert window.web_hint.isHidden() and not window.open_post.isHidden()
    assert "PRIVATE" not in message + window.parse_log
    window.version_process.shutdown()
    window.close()
    app.processEvents()


def test_settings_only_retry_the_same_failed_post(monkeypatch):
    monkeypatch.setattr(ui, "douyin_link", lambda _: False)
    app = QApplication.instance() or QApplication([])
    w = ui.Window()
    monkeypatch.setattr(ui.Process, "start", lambda *a, **k: None)
    monkeypatch.setattr(ui.QInputDialog, "getItem", lambda *a: ("抖音", True))
    requested = []
    def verify(parent, site, url):
        requested.append(url)
        return b"fixture"
    monkeypatch.setattr(verification, "verify_site", verify)
    w.input.setPlainText("http://www.douyin.com/video/6961737630602652936?x=123")
    w.parse()
    w.parse_line("WARNING: [Douyin] Failed to download web detail JSON: HTTP Error 403")
    w.parse_line("ERROR: [Douyin] Fresh cookies (not necessarily logged in) are needed")
    w.parse_done(1, False)
    assert "未使用" in w.notice.text() and not w.web_hint.isHidden()
    w.change_session(web=True)
    assert requested == ["https://www.douyin.com/video/6961737630602652936"]
    assert w.parser.cookies == b"fixture" and w.pending_verification is None
    w.parse_line("ERROR: [Douyin] Fresh cookies (not necessarily logged in) are needed")
    w.parse_done(1, False)
    assert "本次已传入" in w.notice.text()
    w.input.setPlainText("https://vimeo.com/123")
    w.change_session(web=True)
    assert requested[-1] is None and w.parser is None
    w.version_process.shutdown()
    w.close()
    app.processEvents()


def test_douyin_import_profile_isolated_and_reused(monkeypatch):
    from app.public_post import PublicPost
    from PySide6.QtWebEngineWidgets import QWebEngineView
    app = QApplication.instance() or QApplication([])
    w = ui.Window()
    data = b"# Netscape HTTP Cookie File\n#HttpOnly_.douyin.com\tTRUE\t/\tTRUE\t0\ttest\tfixture\n"
    profile = verification.imported_douyin_profile(w, data)
    assert profile.isOffTheRecord()
    w.apply_session("抖音", data, profile)
    w.apply_session("Vimeo", b"other")
    assert w.douyin_profile is profile
    monkeypatch.setattr(QWebEngineView, "setUrl", lambda *args: None)
    captured = []
    def inspect(dialog):
        captured.append(dialog.profile)
        dialog.reject()
        return 0
    monkeypatch.setattr(PublicPost,"start",inspect)
    w.input.setPlainText("https://www.douyin.com/video/12345678901")
    w.parse()
    assert captured==[profile] and not w.parser
    w.change_session("抖音",clear=True)
    assert not w.douyin_profile and w.sessions=={"Vimeo":b"other"}
    w.version_process.shutdown()
    w.close()
    app.processEvents()
