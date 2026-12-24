import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from app import main as ui
from app.core import needs_session, site_args
from app.process import Process
from app.sites import CookieError, SITES, normalize, read_cookies, site_for

HEADER = "# Netscape HTTP Cookie File\n"


@pytest.mark.parametrize("site", SITES)
def test_isolate_each_site(tmp_path, site):
    path = tmp_path / "export.txt"
    root = SITES[site][0]
    url = "https://www." + root + "/video/1"
    body = HEADER + "".join(f"#HttpOnly_.{roots[0]}\tTRUE\t/\tFALSE\t0\tsid\tfake-{i}\n"
                            for i, roots in enumerate(SITES.values()))
    path.write_text(body, encoding="utf-8-sig")
    data = read_cookies(path, site)
    assert data.count(b"fake-") == 1 and f".{root}\tTRUE\t/\tTRUE".encode() in data
    assert site_for(url) == site
    assert site_for(f"https://{root}.example.org/") is None
    assert site_for(f"https://evil{root}/") is None
    assert site_for(f"http://{root}/") is None
    assert site_for(f"https://x@{root}/") is None
    assert path.read_text("utf-8-sig") == body


@pytest.mark.parametrize("body,reason", [
    ("{}", "格式"),
    (HEADER + ".vimeo.com\tTRUE\t/\tTRUE\t1\tsid\tFAKE", "过期"),
    (HEADER + ".com\tTRUE\t/\tTRUE\t0\tsid\tFAKE", "没有"),
    (HEADER + ".youtube.com\tTRUE\t/\tTRUE\t0\tsid\tFAKE", "没有"),
    ("x" * 2097153, "2 MB")], ids=["json", "expired", "parent", "wrong-site", "large"])
def test_bad_cookie(tmp_path, body, reason):
    path = tmp_path / "data.txt"
    path.write_text(body, encoding="utf8")
    with pytest.raises(CookieError, match=reason) as err:
        read_cookies(path, "Vimeo")
    assert "FAKE" not in str(err.value)


def test_link_variants():
    assert normalize("https://www.ixigua.com/12345") == "https://www.ixigua.com/12345/"
    assert normalize("https://www.douyin.com/?modal_id=123456789012") == "https://www.douyin.com/video/123456789012"
    assert normalize("https://youtu.be/1234567890a") == "https://www.youtube.com/watch?v=1234567890a"
    assert normalize("https://m.youku.com/video/id_XX==.html") == "https://v.youku.com/v_show/id_XX==.html"
    assert normalize("https://m.facebook.com/watch/?v=1") == "https://www.facebook.com/watch/?v=1"
    assert normalize("https://vimeo.com/123/abc") == "https://vimeo.com/123/abc"
    note = "a" * 24
    assert normalize(f"https://www.rednote.com/explore/{note}?xsec_token=test").endswith(
        f"xiaohongshu.com/explore/{note}?xsec_token=test")
    assert site_args("https://www.kuaishou.com/short-video/abc")
    assert not site_args("https://www.bilibili.com/video/abc")
    assert needs_session("ERROR: Fresh cookies (not necessarily logged in) are needed")
    assert needs_session("ERROR: Sign in to confirm")
    for error in ("-6004", "HTTP Error 403", "Timeout", "No video formats found", "Unsupported URL"):
        assert not needs_session(error)


@pytest.mark.parametrize("action", ["finish", "cancel", "missing"])
def test_temp_copy_cleanup(action):
    app = QApplication.instance() or QApplication([])
    proc = Process()
    proc.cookies = b"# Netscape HTTP Cookie File\n.vimeo.com\tTRUE\t/\tTRUE\t0\tsid\tFAKE\n"
    proc.start("no-such-file-vd.exe" if action == "missing" else sys.executable, ["-V"])
    path = Path(proc.p.arguments()[1])
    assert "FAKE" not in str(proc.p.arguments())
    if action == "cancel":
        proc.cancel()
    proc.p.waitForFinished(8000)
    app.processEvents()
    assert not path.exists() and proc.cookies is None


def test_prompt_import_clear_and_exit(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    path = tmp_path / "test.txt"
    path.write_text(HEADER + ".youtube.com\tTRUE\t/\tTRUE\t0\tsid\tFAKE\n", encoding="utf8")
    monkeypatch.setattr(ui, "choose_cookie_file", lambda parent, site: (site, str(path), False))
    monkeypatch.setattr(ui.Process, "start", lambda *a, **k: None)
    window.input.setPlainText("https://youtu.be/1234567890a")
    window.parse()
    assert not window.parser.cookies
    window.parse_line("ERROR: Sign in to confirm")
    window.parse_done(1, False)
    assert not window.session_hint.isHidden()
    assert not window.web_hint.isHidden() and not window.open_post.isHidden()
    assert "重试" in window.session_hint.text()
    window.session_hint.click()
    assert window.session_site == "YouTube"
    assert not window.session_for("https://www.facebook.com/")
    assert window.parsed_url == "https://www.youtube.com/watch?v=1234567890a"
    assert b"FAKE" in window.parser.cookies
    window.parse_line("ERROR: Sign in to confirm FAKE")
    window.parse_done(1, False)
    assert "FAKE" not in window.parse_log and "FAKE" not in window.notice.text()
    assert "仍要求验证" in window.notice.text()
    window.clear_session.click()
    assert not window.session_data
    window.change_session("YouTube")
    window.version_process.shutdown()
    window.close()
    app.processEvents()
    assert window.session_data is None
    assert "FAKE" not in str(window.config) and str(path) not in str(window.config)
