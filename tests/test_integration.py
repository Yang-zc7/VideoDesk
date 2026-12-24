"""Real local HTTP + real yt-dlp/FFmpeg. Generated fixtures do not prove any website works."""
import json
import os
import re
import socket
import subprocess
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from app import main as ui
from app.core import bundled, dependencies, check_streams

pytestmark = pytest.mark.skipif(bool(dependencies()), reason="需要先准备真实的 Windows 下载依赖")


def spin(app, predicate, timeout=75):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return
        time.sleep(.01)
    raise AssertionError("等待真实子进程完成超时")


@pytest.fixture(scope="module")
def media_server(tmp_path_factory):
    root = tmp_path_factory.mktemp("media")
    subprocess.run([str(bundled("ffmpeg.exe")), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=600:sample_rate=44100", "-t", "4", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", "-c:a", "aac", str(root / "sample.mp4")], check=True, capture_output=True)
    subprocess.run([str(bundled("ffmpeg.exe")), "-v", "error", "-i", str(root / "sample.mp4"), "-c", "copy",
        "-f", "dash", "-init_seg_name", "init-$RepresentationID$.m4s", "-media_seg_name", "chunk-$RepresentationID$-$Number$.m4s", "manifest.mpd"], cwd=root, check=True, capture_output=True)
    (root / "dash.html").write_text('<html><title>中文测试 标题</title><video src="/manifest.mpd"></video></html>', "utf-8")
    class Handler(SimpleHTTPRequestHandler):
        broken = False
        missing_segment = False
        slow = False
        ranges = 0
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)
        def log_message(self, *_):
            pass
        def do_GET(self):
            if type(self).missing_segment and self.path == "/part-0-00003.m4s":
                self.send_error(404)
                return
            if self.path == "/short":
                self.send_response(302)
                self.send_header("Location", "/sample.mp4")
                self.end_headers()
                return
            if self.path == "/slow.mp4":
                self.path = "/sample.mp4"
            super().do_GET()
        def send_head(self):
            path = Path(self.translate_path(self.path))
            if path.is_file() and self.headers.get("Range"):
                match = re.match(r"bytes=(\d+)-", self.headers["Range"])
                if match:
                    start = int(match[1])
                    size = path.stat().st_size
                    if start >= size:
                        self.send_error(416)
                        return None
                    f = path.open("rb")
                    f.seek(start)
                    self.send_response(206)
                    self.send_header("Content-Type", self.guess_type(str(path)))
                    self.send_header("Content-Length", str(size - start))
                    self.send_header("Content-Range", f"bytes {start}-{size-1}/{size}")
                    self.send_header("Accept-Ranges", "bytes")
                    self.end_headers()
                    type(self).ranges += 1
                    return f
            return super().send_head()
        def copyfile(self, src, dst):
            try:
                count = 0
                while block := src.read(4096):
                    dst.write(block)
                    dst.flush()
                    count += len(block)
                    if type(self).broken and self.path.endswith(".mp4") and count >= 8192:
                        self.connection.shutdown(socket.SHUT_RDWR)
                        return
                    if type(self).slow:
                        time.sleep(.15)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", Handler, root
    server.shutdown()


@pytest.fixture
def window(tmp_path):
    app = QApplication.instance() or QApplication([])
    w = ui.Window()
    w.directory.setText(str(tmp_path / "中文 空格目录"))
    w.show()
    yield app, w
    w.closing = True
    for process in (w.parser, w.runner, w.version_process):
        if process and not process.done:
            process.shutdown()
    w.active = None
    for task in w.tasks:
        if task.state == "等待":
            task.state = "已取消"
    w.close()
    app.processEvents()


def parse(app, w, url):
    w.input.setPlainText("分享文案：" + url + " 复制链接打开")
    w.parse()
    spin(app, lambda: w.parser is None)
    assert w.info, w.notice.text() + w.parse_log


def add(w, mode=0, title="中文标题 / 非法字符:测试"):
    w.info["title"] = title
    w.mode.setCurrentIndex(mode)
    w.add_task()
    return w.tasks[-1]


def test_real_queue_all_modes_and_collision(window, media_server):
    app, w = window
    url, _, _ = media_server
    parse(app, w, url + "/short")
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    timer.start(20)
    first = add(w, 0)
    second = add(w, 1)
    third = add(w, 2)
    assert len(w.tasks) == 3
    # Repeated click while queued must not add another identical task.
    w.add_task()
    assert len(w.tasks) == 3
    spin(app, lambda: all(t.state in ("完成", "失败") for t in w.tasks), 180)
    assert all(t.state == "完成" for t in w.tasks), [(t.state, t.logs) for t in w.tasks]
    assert len(ticks) > 50, "界面事件循环没有保持响应"
    assert max(b-a for a, b in zip(ticks, ticks[1:])) < 2
    timer.stop()
    for task in w.tasks:
        p = Path(task.final)
        assert p.is_file() and p.stat().st_size > 100
        probe = json.loads(subprocess.check_output([str(bundled("ffprobe.exe")), "-v", "error", "-show_streams", "-of", "json", str(p)]))
        check_streams(probe, task.mode)
    collision = add(w, 0)
    spin(app, lambda: collision.state in ("完成", "失败"))
    assert collision.state == "完成", collision.logs
    assert collision.final != first.final
    assert Path(first.final).exists()
    assert Path(third.final).suffix == ".mp3"


def test_real_dash_merge(window, media_server):
    app, w = window
    url, _, _ = media_server
    parse(app, w, url + "/manifest.mpd")
    assert w.quality.count() > 1
    w.quality.group.button(1).click()
    assert w.quality.currentData().height == 180
    task = add(w)
    spin(app, lambda: task.state in ("完成", "失败"))
    assert task.state == "完成", task.logs
    assert "Merg" in task.logs or "merg" in task.logs.lower()


def test_real_2k_4k_selection_and_output(window, media_server):
    app, w = window
    url, _, root = media_server
    # One real multi-resolution DASH manifest, two H.264 tracks and one AAC track.
    subprocess.run([str(bundled("ffmpeg.exe")), "-v", "error",
        "-f", "lavfi", "-i", "color=c=navy:s=3840x2160:r=4",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
        "-t", "1", "-map", "0:v", "-map", "0:v", "-map", "1:a",
        "-filter:v:1", "scale=2560:1440", "-c:v", "libx264", "-preset", "ultrafast",
        "-threads:v", "2", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-f", "dash", "-adaptation_sets", "id=0,streams=v id=1,streams=a",
        "-init_seg_name", "uhd-init-$RepresentationID$.m4s",
        "-media_seg_name", "uhd-$RepresentationID$-$Number$.m4s", "uhd.mpd"],
        cwd=root, check=True, capture_output=True, timeout=45)
    parse(app, w, url + "/uhd.mpd")
    buttons = w.quality.group.buttons()
    assert [b.text() for b in buttons] == ["最佳可用", "4K (mp4)", "2K (mp4)"]
    assert w.quality.resolved() == w.quality.options[1]
    tasks = []
    for b in buttons[1:]:
        b.click()
        w.add_btn.click()
        tasks.append(w.tasks[-1])
    assert len(w.tasks) == 2
    spin(app, lambda: all(t.state in ("完成", "失败") for t in tasks), 100)
    for task, size in zip(tasks, [(3840, 2160), (2560, 1440)]):
        assert task.state == "完成", task.logs
        data = json.loads(subprocess.check_output([str(bundled("ffprobe.exe")), "-v", "error",
            "-show_streams", "-of", "json", task.final]))
        check_streams(data, "video")
        video = next(s for s in data["streams"] if s["codec_type"] == "video")
        assert (video["width"], video["height"]) == size
        assert Path(task.final).suffix == ".mp4"


def test_missing_fragment_fails_then_recovers_all_frames(window, media_server):
    app, w = window
    url, handler, root = media_server
    subprocess.run([str(bundled("ffmpeg.exe")), "-v", "error", "-f", "lavfi", "-i",
        "testsrc2=s=320x180:r=10", "-f", "lavfi", "-i", "sine=frequency=400", "-t", "6",
        "-g", "10", "-sc_threshold", "0", "-threads", "2", "-c:v", "libx264", "-preset",
        "ultrafast", "-c:a", "aac", "-seg_duration", "1", "-f", "dash",
        "-init_seg_name", "part-init-$RepresentationID$.m4s",
        "-media_seg_name", "part-$RepresentationID$-$Number%05d$.m4s", "missing.mpd"],
        cwd=root, check=True, capture_output=True, timeout=30)
    parse(app, w, url + "/missing.mpd")
    w.quality.group.button(1).click()
    handler.missing_segment = True
    try:
        task = add(w)
        spin(app, lambda: task.state in ("完成", "失败"))
        assert task.state == "失败" and not task.reconnected, task.logs
        assert "分片" in w.notice.text(), task.attempt_log
        assert not list(Path(task.directory).glob("*.mp4"))
    finally:
        handler.missing_segment = False
    failed_stage = task.stage
    w.tree.setCurrentItem(task.item)
    w.retry_selected()
    assert task.stage != failed_stage
    spin(app, lambda: task.state in ("完成", "失败"))
    assert task.state == "完成", task.logs
    probe = subprocess.check_output([str(bundled("ffprobe.exe")), "-v", "error", "-count_frames",
        "-show_entries", "stream=codec_type,nb_read_frames", "-of", "json", task.final])
    frames = {s["codec_type"]: int(s["nb_read_frames"]) for s in json.loads(probe)["streams"]}
    assert frames["video"] == 60 and frames["audio"] > 0


def test_cancel_retry_and_waiting_removal(window, media_server):
    app, w = window
    url, handler, _ = media_server
    parse(app, w, url + "/slow.mp4")
    handler.slow = True
    try:
        task = add(w)
        queued = add(w, 1)
        w.tree.setCurrentItem(queued.item)
        w.cancel_selected()
        assert queued not in w.tasks
        spin(app, lambda: any(Path(task.stage).glob("*.part")))
        w.tree.setCurrentItem(task.item)
        w.cancel_selected()
        spin(app, lambda: task.state == "已取消")
        assert task.state != "完成"
        assert any(Path(task.stage).glob("*.part"))
        handler.slow = False
        w.retry_selected()
        spin(app, lambda: task.state in ("完成", "失败"))
        assert task.state == "完成", task.logs
    finally:
        handler.slow = False


def test_connection_interruption_and_retry(window, media_server):
    app, w = window
    url, handler, _ = media_server
    parse(app, w, url + "/sample.mp4")
    handler.broken = True
    before = handler.ranges
    try:
        task = add(w)
        spin(app, lambda: task.state in ("完成", "失败"), 120)
        assert task.state == "失败", task.logs
        assert not task.final or not Path(task.final).exists()
        handler.broken = False
        w.tree.setCurrentItem(task.item)
        w.retry_selected()
        spin(app, lambda: task.state in ("完成", "失败"))
        assert task.state == "完成", task.logs
        assert handler.ranges > before, "服务器提供 Range 时应尝试断点续传"
    finally:
        handler.broken = False


@pytest.mark.parametrize("mode,processor", [(2, "ExtractAudio"), (0, "Merger")])
def test_real_ffmpeg_failure_never_completes(window, media_server, monkeypatch, mode, processor):
    app, w = window
    url, _, _ = media_server
    parse(app, w, url + ("/manifest.mpd" if processor == "Merger" else "/sample.mp4"))
    original = ui.engine_args
    monkeypatch.setattr(ui, "engine_args", lambda: original() + ["--postprocessor-args", f"{processor}:-f __invalid_container__"])
    task = add(w, mode)
    spin(app, lambda: task.state in ("完成", "失败"))
    assert task.state == "失败", task.logs
    assert "ffmpeg" in task.logs.lower() or "postprocess" in task.logs.lower()
    assert not any(Path(task.directory).glob("*.mp3"))
    assert not any(Path(task.directory).glob("*.mp4"))


def test_parse_failure_cancel_and_timeout(window, media_server):
    app, w = window
    url, _, _ = media_server
    w.input.setPlainText("无效输入")
    w.parse()
    assert w.parser is None and "无效" in w.notice.text()
    w.input.setPlainText(url + "/missing")
    w.parse()
    spin(app, lambda: w.parser is None)
    assert w.info is None and "失败" in w.notice.text()
    w.input.setPlainText(url + "/sample.mp4")
    w.parse()
    w.cancel_parse()
    spin(app, lambda: w.parser is None)
    assert "取消" in w.notice.text()
    w.parse()
    w.parser.timer.start(1)
    spin(app, lambda: w.parser is None)
    assert "超时" in w.notice.text()


def test_missing_dependency_disables_parse(window, monkeypatch):
    _, w = window
    monkeypatch.setattr(ui, "dependencies", lambda: ["ffmpeg.exe"])
    assert not w.check_dependencies()
    assert not w.parse_btn.isEnabled()
    assert "ffmpeg.exe" in w.notice.text()


def test_auto_reconnect_retains_partial_and_single_task(window, media_server):
    app, w = window
    url, handler, _ = media_server
    parse(app, w, url + "/sample.mp4")
    before = handler.ranges
    handler.broken = True
    try:
        task = add(w)
        spin(app, lambda: w.reconnect_timer.isActive() or task.state in ("失败","完成"), 90)
        assert w.reconnect_timer.isActive(), task.logs
        assert w.active is task and len(w.tasks) == 1
    finally:
        handler.broken = False
    spin(app, lambda: task.state in ("失败", "完成"))
    assert task.state == "完成" and task.reconnected, task.logs
    assert handler.ranges > before
    assert task.logs.count("仅自动重试一次") == 1


def test_public_post_queue(window, media_server, monkeypatch):
    from app.public_post import PublicPost
    from PySide6.QtWebEngineWidgets import QWebEngineView
    app, w = window
    base, _, root = media_server
    post = "https://www.douyin.com/video/1234567890123456789"
    monkeypatch.setattr(QWebEngineView, "setUrl", lambda *args: None)
    w.input.setPlainText(post)
    w.apply_session("抖音", b"synthetic")
    def local_player(self):
        self.title, self.urls = "网页测试", [base + "/sample.mp4?temp=demo-private"]
        self.read_header()
    monkeypatch.setattr(PublicPost, "start", local_player)
    w.parse_btn.click()
    spin(app, lambda: w.parser is None)
    assert w.public_media and w.info and w.info["title"] == "网页测试", w.notice.text()
    assert w.add_btn.isEnabled()
    w.add_task()
    spin(app, lambda: w.active is not None)
    assert not w.runner.cookie_file
    assert "--load-info-json" in w.runner.p.arguments()
    assert "demo-private" not in str(w.runner.p.arguments())
    w.clear_input()
    assert w.public_media is None and w.tasks[0].public_media
    spin(app, lambda: w.tasks[0].state in ("完成", "失败"))
    task = w.tasks[0]
    assert task.state == "完成", task.logs
    assert Path(task.final).read_bytes() == (root / "sample.mp4").read_bytes()
    assert "demo-private" not in task.logs + str(w.records)


def test_real_batch(window, media_server):
    from app.batch import Batch
    app, w = window
    base, _, root = media_server
    b = Batch(w)
    b.edit.setPlainText("\n".join(base+x for x in ["/sample.mp4", "/missing.mp4", "/sample.mp4", "/short"]))
    b.begin()
    spin(app, lambda: not b.running, 150)
    assert b.added == 2 and len(w.tasks) == 2
    spin(app, lambda: all(t.state in ("完成","失败") for t in w.tasks), 120)
    assert all(t.state=="完成" and Path(t.final).read_bytes()==(root/"sample.mp4").read_bytes() for t in w.tasks)
    b.close()
