import json
from pathlib import Path

import pytest
from app.core import links, safe_name, redact, explain, video_selector, quality_options, summarize, publish_file, check_streams


def test_plain_and_share_links():
    assert links("https://www.bilibili.com/video/BV1xx") == ["https://www.bilibili.com/video/BV1xx"]
    assert links("快来看！ https://v.douyin.com/ABC/ 复制此链接") == ["https://v.douyin.com/ABC/"]
    assert links("分享 https://x.test/视频.mp4，点击打开") == ["https://x.test/视频.mp4"]
    assert links("https://a.test/1 https://a.test/1 https://b.test/2") == ["https://a.test/1", "https://b.test/2"]
    assert links("不是链接 www.test.test ftp://a.test") == []
    assert links("https://user:secret@example.com/video") == []
    assert links("https://[invalid") == []


@pytest.mark.parametrize("name", ["CON", "aux.txt", "NUL", "LPT1.mp4", "中文: 标题/?.", "a" * 300])
def test_windows_filenames(name):
    value = safe_name(name)
    assert value and len(value) <= 70
    assert not any(c in value for c in '<>:"/\\|?*')
    assert not value.endswith((" ", "."))
    assert value.split(".")[0].upper() not in ("CON", "AUX", "NUL", "LPT1")


def test_redaction():
    value = redact("ERROR https://a.test/private/token123?q=secret\nCookie: secret\nAuthorization: Bearer secret\nfailed")
    assert "secret" not in value and "token123" not in value
    assert "failed" in value


def test_errors_are_distinct():
    assert "空间不足" in explain("No space left on device")
    assert "权限" in explain("Permission denied")
    assert "登录" in explain("Sign in to confirm")
    assert "暂不支持" in explain("Unsupported URL")
    assert "删除" in explain("HTTP Error 404")
    assert "合并" in explain("ffmpeg conversion failed")
    assert "无法确定" in explain("Unexpected internal foo")


def test_formats_are_real():
    info = {"formats": [{"height": 1080, "vcodec": "avc1"}, {"height": 720, "vcodec": "vp9"}, {"height": None, "vcodec": "none"}]}
    choices = quality_options(info)
    assert [c.label for c in choices] == ["1080p", "720p"]
    assert "[height=720]" in video_selector(choices[1])
    for branch in video_selector().split("/"):
        assert "+ba" in branch or "[acodec!=none]" in branch or "[acodec!=?none]" in branch


def test_video_dimensions_without_codec_and_portrait_order():
    from app.core import estimate_sizes
    formats = [dict(ext="mp4", height=1280, width=720, filesize=200),
               dict(ext="mp4", height=1080, width=1920, filesize=300),
               dict(ext="jpg", height=2160, width=3840),
               dict(ext="mp4", height=2160, width=3840, vcodec="none"),
               dict(ext="mp4", height=2160, width=3840, has_drm=True)]
    info = {"formats": formats}
    best, other = quality_options(info)
    assert (best.name, other.name) == ("1080p", "720p")
    assert "[height=1280][width=720]" in video_selector(other)
    assert estimate_sizes(info, "video", best)[0] == 300
    assert not best.mp4


def test_silent_video_rejected_before_queueing():
    with pytest.raises(ValueError, match="缺少音轨"):
        summarize({"formats": [dict(ext="mp4", height=1280, width=720, acodec="none")]})


def test_bili_tier_and_actual_dimensions_are_distinct():
    stream = dict(width=1920, height=900, quality=80, vcodec="avc1", acodec="none", ext="mp4")
    info = {"extractor":"BiliBili", "formats":[stream, dict(stream, vcodec="av01"),
            dict(stream, height=2160, quality=120, has_drm=True),
            dict(vcodec="none", acodec="aac", ext="m4a")]}
    choice, = quality_options(info)
    assert choice.label == "1080p (mp4)" and "1920 × 900" in choice.detail
    assert "[quality=80]" in video_selector(choice)
    info["extractor"] = "Other"
    assert quality_options(info)[0].label == "900p (mp4)"
    info["formats"][-1]["ext"] = "webm"
    assert quality_options(info)[0].label == "900p"
    info["formats"].pop()
    assert quality_options(info) == []


def test_reject_playlist_and_live():
    for info in ({"_type": "playlist", "entries": []}, {"_type": "multi_video"}, {"is_live": True}):
        with pytest.raises(ValueError):
            summarize(info)


def test_publish_collision_and_unicode(tmp_path):
    directory = tmp_path / "中文 空格目录"
    directory.mkdir()
    source = tmp_path / "download.mp4"
    source.write_bytes(b"first")
    first = publish_file(source, directory, "中文 / 标题")
    source.write_bytes(b"second")
    second = publish_file(source, directory, "中文 / 标题")
    assert first != second
    assert first.read_bytes() == b"first" and second.read_bytes() == b"second"


def test_completion_requires_correct_tracks():
    av = {"streams": [{"codec_type": "video"}, {"codec_type": "audio", "codec_name": "aac"}]}
    check_streams(av, "video")
    with pytest.raises(ValueError):
        check_streams({"streams": [{"codec_type": "video"}]}, "video")
    with pytest.raises(ValueError):
        check_streams(av, "mp3")
    with pytest.raises(ValueError):
        check_streams({"streams": [{"codec_type": "audio", "codec_name": "aac"}]}, "mp3")
    check_streams({"streams": [{"codec_type": "audio", "codec_name": "mp3"}]}, "mp3")


def test_download_error_isolation():
    from app.core import last_error, transient_download_error, explain
    assert "分片" in explain("ERROR: fragment 4 not found, unable to continue\nERROR: aborted")
    assert "合并" in explain("ERROR: fragment 4 not found\nERROR: ffmpeg merge failed")
    log = "ERROR: socket timed out\nERROR:\nHTTP Error 403: Forbidden"
    assert last_error(log) == "HTTP Error 403: Forbidden"
    assert not transient_download_error(log)
    assert transient_download_error("ERROR: [WinError 10061] Connection refused")
    for err in ("HTTP Error 429", "HTTP Error 404", "SSL: certificate failed",
                "permission denied", "login required", "Postprocessing: timed out"):
        assert not transient_download_error("ERROR: " + err)


def test_parallel_fragment_error_before_worker_shutdown():
    from app.core import explain, transient_download_error
    failed = "ERROR: \r[download] Got error: HTTP Error 404: Not Found. Giving up after 2 retries\n"
    log = failed + "ERROR: write to closed file\n"
    assert "分片" in explain(log) and "404" in explain(log)
    assert not transient_download_error(log)
    assert "分片" not in explain("ERROR: write to closed file")
    assert "合并" in explain(failed + "ERROR: ffmpeg merge failed")


def test_disk_estimate_for_merge_audio_and_unknown_sizes():
    from app.core import workspace_bytes
    reserve = 64 * 1024 * 1024
    video = dict(vcodec="h264", acodec="none", filesize=1000, height=720)
    audio = dict(vcodec="none", acodec="aac", filesize=300)
    info = {"formats": [video, audio]}
    assert workspace_bytes(info, "video", None) == reserve + 2600
    assert workspace_bytes(info, "audio", None) == reserve + 300
    assert workspace_bytes(info, "mp3", None) == reserve + 600
    assert workspace_bytes({"formats": [{"filesize_approx": 200000}]}, "video", None) == reserve


def test_preview_estimates_include_merge_and_selected_quality():
    from app.core import estimate_sizes, Quality, display_bytes, RESERVE
    info = {"formats": [
        dict(vcodec="none", acodec="aac", ext="m4a", filesize=300),
        dict(vcodec="h264", acodec="none", height=360, ext="mp4", filesize_approx=1000),
        dict(vcodec="h264", acodec="none", height=720, ext="mp4", filesize=2200),
    ]}
    assert estimate_sizes(info, "video", None) == (2500, RESERVE + 5000)
    q = Quality(360, None, None, True)
    assert estimate_sizes(info, "video", q) == (1300, RESERVE + 2600)
    assert estimate_sizes(info, "audio", q) == (300, RESERVE + 300)
    assert estimate_sizes(info, "mp3", q) == (None, None)
    info["formats"][0].pop("filesize")
    assert estimate_sizes(info, "video", q) == (None, None)
    assert display_bytes(0) == "0 B" and display_bytes(None) == "暂时未知"


def test_preview_muxed_media():
    from app.core import estimate_sizes, RESERVE
    info = {"duration": 10, "formats": [dict(vcodec="h264", acodec="aac", ext="mp4", filesize=1000000, abr=128)]}
    assert estimate_sizes(info, "video", None) == (1000000, RESERVE + 1000000)
    assert estimate_sizes(info, "audio", None) == (160000, RESERVE + 1160000)


def test_native_rate_choices_preserve_low_quality_and_estimates():
    from app.core import RESERVE, estimate_sizes, workspace_bytes
    source = dict(vcodec="avc1", acodec="aac", ext="mp4", width=720, height=1280)
    info = {"formats": [dict(source, fps=59.98, filesize=700),
                        dict(source, fps=29.98, filesize=330),
                        dict(source, fps=30, filesize=330),
                        dict(source, fps=24, has_drm=True),
                        dict(source, width=360, height=640, fps=30, filesize=130)]}
    fast, normal, low = quality_options(info)
    assert [q.fps for q in (fast, normal, low)] == [60, 30, None]
    assert fast.name == normal.name == "720p" and low.name == "360p"
    assert "[fps>=29.5][fps<30.5]" in video_selector(normal)
    assert "fps" not in video_selector(low)
    assert estimate_sizes(info, "video", normal)[0] == 330
    assert workspace_bytes(info, "video", fast) == 700 + RESERVE
