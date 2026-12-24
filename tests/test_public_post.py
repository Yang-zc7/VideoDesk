import json

import pytest

from app.public_post import embed_url, player_sources, public_info
from app.sites import normalize


POST = normalize("https://www.douyin.com/jingxuan?modal_id=1234567890123456789")
MEDIA = "https://v5-test.zjcdn.com/video/clip?temp=example"


def test_exact_work_and_deduplicated_sources():
    raw = json.dumps([POST, "作品 - 抖音", ["blob:sample", MEDIA, MEDIA]])
    assert player_sources(raw, POST) == ("作品", [MEDIA])
    assert not player_sources(raw, POST[:-1] + "7")


@pytest.mark.parametrize("url", [
    "http://v1.zjcdn.com/123", "https://v1.zjcdn.com.attacker.invalid/123", "file:///demo",
    "https://test@v1.zjcdn.com/media", "https://v1.zjcdn.com:444/clip",
    "https://www.douyin.com/client.exe", MEDIA + "\nnext", "blob:video", "https://127.0.0.1/test"
])
def test_reject_other_sources(url):
    assert not player_sources(json.dumps([POST, "作品", [url]]), POST)


def test_embed_requires_exact_origin_and_work():
    target = embed_url(POST)
    assert target == "https://open.douyin.com/player/video?vid=1234567890123456789"
    raw = json.dumps([target, "作品", [MEDIA]])
    assert player_sources(raw, POST, embedded=True) == ("作品", [MEDIA])
    assert not player_sources(raw, POST)
    for other in (target[:-1]+"7", target+"&vid=11111111111", target.replace(".com", ".com.invalid"), POST):
        assert not player_sources(json.dumps([other, "其他", [MEDIA]]), POST, embedded=True)


def test_player_fallback_and_cancellation(monkeypatch):
    from PySide6.QtCore import QUrl, QEvent
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from app.public_post import PublicPost
    app = QApplication.instance() or QApplication([])
    opened = []
    monkeypatch.setattr(QWebEngineView, "setUrl", lambda view, url: opened.append(url.toString()))
    job = PublicPost(None, POST)
    job.open_target()
    assert opened == [embed_url(POST)]
    job.full_page()
    job.full_page()
    assert opened == [embed_url(POST), POST]
    job.received(json.dumps([embed_url(POST), "过期结果", [MEDIA]]))
    assert job.reply is None
    job.cancel()
    job.open_target()
    job.full_page()
    assert len(opened) == 2
    job.deleteLater()
    short = PublicPost(None, "https://v.douyin.com/AbCd123/")
    short.resolve_short(QUrl(POST))
    app.processEvents()
    assert short.post == POST and opened[-1] == embed_url(POST)
    monkeypatch.setattr(short.page, "url", lambda: QUrl(embed_url(POST)))
    short.received("restricted")
    short.full_page()
    assert short.done and "限制下载" in short.error and len(opened) == 3
    short.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_require_both_tracks():
    probe = {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 720, "height": 1280}],
             "format": {"duration": "6.5"}}
    with pytest.raises(StopIteration):
        public_info(POST, "demo", MEDIA, probe, 12000)
    probe["streams"].append({"codec_type": "audio", "codec_name": "aac"})
    data = public_info(POST, "demo", MEDIA, probe, 12000)
    assert data["formats"][0]["height"] == 1280 and data["duration"] == 6.5



def test_douyin_one_action(monkeypatch):
    from PySide6.QtWidgets import QApplication, QPushButton
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from app.main import Window
    from app.public_post import PublicPost
    from app.link_input import copied_video
    from app.sites import douyin_link
    app = QApplication.instance() or QApplication([])
    w = Window()
    seen = []
    monkeypatch.setattr(PublicPost, "start", lambda job: seen.append(job.post))
    w.say("已保存（MP4）")
    w.receive_links("分享 https://www.douyin.com/jingxuan?modal_id=1234567890123456789")
    QTest.qWait(200)
    assert seen == [POST] and w.parser and "已保存" not in w.notice.text()
    assert not any("会话解析" in b.text() or "公开网页" in b.text() for b in w.findChildren(QPushButton))
    guest = w.parser.profile
    assert guest.isOffTheRecord() and guest is w.douyin_guest and not w.douyin_profile
    assert w.parser.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.receive_links("https://v.douyin.com/AbCd123/")
    QTest.qWait(200)
    assert len(seen)==2 and douyin_link(seen[1])
    assert w.parser.profile is guest
    w.cancel_parse()
    w.apply_session("抖音", None)
    assert not w.douyin_guest
    assert w.parser is None and not w.info
    assert not copied_video(POST, {})
    assert copied_video(POST, {"抖音":True})==POST
    assert not copied_video("https://www.douyin.com/settings", {"抖音":True})
    assert not copied_video(POST+" https://example.org", {"抖音":True})
    assert not douyin_link("https://v.douyin.com.evil.org/abc")
    w.receive_links(POST+"\nhttps://vimeo.com/12345")
    assert not w.batch.isHidden() and len(w.batch.urls)==2 and not w.tasks
    w.version_process.shutdown()
    w.close()
    app.processEvents()


def test_extra_native_tiers_keep_selection_and_queued_file(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    from app.main import Window
    from app.public_post import PublicPost
    from app.core import summarize
    from app.white_ui import update_mode
    app = QApplication.instance() or QApplication([])
    w = Window()
    monkeypatch.setattr(w, "start_next", lambda: None)
    monkeypatch.setattr(PublicPost, "start", lambda job: None)
    w.directory.setText(str(tmp_path))
    def media(height):
        probe = {"streams": [dict(codec_type="video", codec_name="h264", width=height*16//9, height=height),
                            dict(codec_type="audio", codec_name="aac")], "format": {"duration": "6.5"}}
        return public_info(POST, "demo", MEDIA+str(height), probe, height*100)
    try:
        w.parsed_url = POST
        w.public_media = media(720)
        w.info = summarize(w.public_media)
        from app.core import quality_options
        w.quality.set_options(quality_options(w.info))
        update_mode(w)
        w.quality.group.button(1).click()
        job = w.more_job = PublicPost(w, POST)
        job.ended.connect(w.more_finished)
        job.info = media(1080)
        job.info["formats"] += media(360)["formats"]
        job.accept()
        assert [q.height for q in w.quality.options[1:]] == [1080, 720, 360]
        assert w.quality.currentData().height == 720
        w.quality.group.button(3).click()
        w.add_task()
        w.quality.group.button(1).click()
        assert w.tasks[0].public_media["formats"] == media(360)["formats"]
        assert len(w.public_media["formats"]) == 3
        assert "temp=example" not in str(w.info)
    finally:
        w.tasks.clear()
        w.version_process.shutdown()
        w.close()
        app.processEvents()
