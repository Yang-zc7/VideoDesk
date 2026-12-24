"""Offline regression tests for single-work links and public metadata."""
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import explain, quality_options
from app.link_input import copied_video
from app.main import Window
from app.sites import kuaishou_link


@pytest.mark.parametrize("path", ["www.kuaishou.com/short-video/abc123?from=share",
                                 "c.kuaishou.com/fw/photo/abc123", "v.kuaishou.com/abc123/"])
def test_public_link(path):
    url = "https://" + path
    window = SimpleNamespace(sessions={"快手": b"fake"})
    assert kuaishou_link(url)
    assert Window.session_for(window, url) is None
    assert copied_video(url, window.sessions) == url
    assert copied_video(url, {}) is None


@pytest.mark.parametrize("url", ["https://www.kuaishou.com/profile/abc123",
                                  "https://v.kuaishou.com.evil.test/abc123",
                                  "https://www.kuaishou.com/short-video/abc/other"])
def test_not_single_link(url):
    assert not kuaishou_link(url)
    assert copied_video(url, {"快手": b"fake"}) is None


@pytest.fixture
def plugin(monkeypatch):
    # The standalone engine is shipped as an exe. Stub only the plugin imports.
    monkeypatch.setitem(sys.modules, "yt_dlp.extractor.common", SimpleNamespace(InfoExtractor=object))
    monkeypatch.setitem(sys.modules, "yt_dlp.utils", SimpleNamespace(
        ExtractorError=lambda message, **kw: ValueError(message),
        int_or_none=lambda n, scale=1: int(n / scale) if n else None))
    root = Path(__file__).resolve().parents[1]
    return runpy.run_path(str(root / "extractors/videodesk/yt_dlp_plugins/extractor/short_video.py"))


def test_identity_and_status(plugin):
    def page(share):
        return "window.INIT_STATE = " + json.dumps({"key.suffix": {
            "result": 1, "photo": {"share_info": share}}}) + ";"
    photo = plugin["_photo"]
    assert photo(page("photoId=abc&other=1"), "abc")
    assert not photo(page("photoId=abc&photoId=xyz"), "abc")
    assert not photo(page("photoId=other"), "abc")
    assert not photo("window.INIT_STATE = {", "abc")
    with pytest.raises(ValueError) as error:
        photo('window.INIT_STATE={"x":{"result":223}}', "abc")
    assert "删除" in explain(str(error.value))


@pytest.mark.parametrize("encrypted", [True, False])
def test_formats(plugin, monkeypatch, encrypted):
    from io import BytesIO
    extractor = plugin["VideoDeskKuaishouIE"]()
    extractor._match_id = lambda url: "abc"
    rep = {"url": "https://vod.kwaicdn.com/file.m3u8", "width": 1080, "height": 1920}
    photo = {"share_info": "photoId=abc", "width": 720, "height": 1280,
             "mainMvUrls": [{"url": "http://cdn.a.kwimgs.com/file.mp4"},
                            {"url": "https://kwimgs.com.invalid/file.mp4"}],
             "manifest": {"adaptationSet": [{"representation": [rep]}]}}
    photo["manifest"]["adaptationSet"][0]["representation"].extend([
        dict(rep, width=360, height=640, url="https://vod.kwaicdn.com/low.mp4"),
        dict(rep, width=240, height=426, hidden=True, url="https://vod.kwaicdn.com/hidden.mp4"),
        dict(rep, width=144, height=256, encrypted=True, url="https://vod.kwaicdn.com/private.mp4")])
    page = "window.INIT_STATE=" + json.dumps({"bucket": {"result": 1, "photo": photo}})
    response = BytesIO(page.encode())
    response.url = "https://c.kuaishou.com/fw/photo/abc"
    opener = SimpleNamespace(open=lambda *a, **kw: response)
    monkeypatch.setitem(extractor._real_extract.__globals__, "build_opener", lambda *a: opener)
    key = "#EXT-X-KEY:METHOD=AES-128\n" if encrypted else ""
    extractor._download_webpage = lambda *a, **kw: "#EXTM3U\n" + key + "1.ts\n#EXT-X-ENDLIST"
    result = extractor._real_extract("https://www.kuaishou.com/short-video/abc")
    assert result["formats"][0]["url"] == "https://cdn.a.kwimgs.com/file.mp4"
    expected = ["720p", "360p"] if encrypted else ["1080p", "720p", "360p"]
    assert [q.name for q in quality_options(result)] == expected
    assert len(result["formats"]) == len(expected)
