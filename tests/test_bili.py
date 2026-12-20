"""Network routing tests use controlled process outcomes, not evidence of platform support."""
import pytest
from PySide6.QtWidgets import QApplication
from app import main as ui
from app.core import bili_video_url, explain

URL = "https://www.bilibili.com/video/BV1WLCZz8EBR/"


def test_video_part_preserved_and_no_unrelated_proxy_change():
    assert bili_video_url(URL + "?spm_id_from=333&p=2&vd_source=x") == URL + "?p=2"
    assert bili_video_url("https://b23.tv/AbCd12") == "https://b23.tv/AbCd12"
    assert bili_video_url("https://m.bilibili.com/video/av123?p=3") == "https://www.bilibili.com/video/av123/?p=3"
    for url in ("https://www.bilibili.com.evil.test/video/BV1WLCZz8EBR/",
                "https://b23.tv.evil.test/a", "https://www.youtube.com/watch?v=abc",
                "https://live.bilibili.com/123", "https://www.bilibili.com:9000/video/av123",
                "https://user:pass@www.bilibili.com/video/av123"):
        assert bili_video_url(url) is None
    for code in (412, 567):
        assert str(code) in explain(f"HTTP Error {code}: request failed")


@pytest.fixture
def routed(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(ui, "DATA", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "dependencies", lambda: [])
    def capture(proc, program, args, timeout=0):
        proc.done = True
        calls.append((proc, args, timeout))
    monkeypatch.setattr(ui.Process, "start", capture)
    w = ui.Window()
    calls.clear()
    w.directory.setText(str(tmp_path))
    w.input.setPlainText(URL)
    yield w, calls
    w.active = w.parser = None
    w.tasks.clear()
    w.close()
    app.processEvents()


def test_network_fallback_once_and_last_error_visible(routed):
    w, calls = routed
    w.parse()
    first, args, timeout = calls[0]
    assert args[args.index("--proxy")+1] == "" and "--force-ipv4" in args and timeout < 90
    first.line.emit("connection timed out")
    first.ended.emit(1, False)
    second, args, _ = calls[1]
    assert "--proxy" not in args and "--force-ipv4" not in args
    second.line.emit("ERROR: [BiliBili] Unable to download webpage: HTTP Error 412: Precondition Failed")
    second.ended.emit(1, False)
    assert len(calls) == 2 and w.parser is None
    assert "412" in w.notice.text() and not w.add_btn.isEnabled()
    assert "timed out" in w.parse_log and "412" in w.parse_log


def test_cancel_and_system_only_never_retry(routed):
    w, calls = routed
    w.parse()
    w.parser.line.emit("HTTP Error 412")
    w.parser.ended.emit(1, True)
    assert len(calls) == 1 and "取消" in w.notice.text()
    w.bili_switch.setChecked(False)
    w.parse()
    assert "--proxy" not in calls[-1][1]
    w.parser.line.emit("HTTP Error 412")
    w.parser.ended.emit(1, False)
    assert len(calls) == 2 and "优先直连" in w.notice.text()


def test_queue_keeps_its_route_and_edit_invalidates_old_result(routed):
    w, calls = routed
    w.parse()
    w.parser.line.emit('{"title":"route-test","formats":[{"height":360,"vcodec":"avc1"}]}')
    w.parser.ended.emit(0, False)
    w.add_task()
    w.input.setPlainText("https://example.org/other")
    assert not w.add_btn.isEnabled() and w.info is None
    w.bili_switch.setChecked(False)
    w.start_next()
    args = calls[-1][1]
    assert args[-1] == URL and "--force-ipv4" in args and args[args.index("--proxy")+1] == ""


def start_test_download(w):
    w.parse()
    w.parser.line.emit('{"title":"断线验证","formats":[{"height":360,"vcodec":"avc1"}]}')
    w.parser.ended.emit(0, False)
    w.add_task()
    w.start_next()
    return w.active


def test_cancel_during_reconnect_and_next_queued(routed):
    w, calls = routed
    first = start_test_download(w)
    w.mode.setCurrentIndex(1)
    w.add_task()
    w.tree.setCurrentItem(first.item)
    w.runner.line.emit("ERROR: HTTPSConnection: [WinError 10061] 连接被拒绝")
    w.runner.ended.emit(1, False)
    assert w.reconnect_timer.isActive()
    assert "拒绝连接" in w.notice.text()
    w.cancel_selected()
    assert not w.reconnect_timer.isActive() and first.state == "已取消"
    w.start_next()
    assert w.active is w.tasks[1]


def test_auto_retry_keeps_url_and_switches_to_one_worker(routed):
    w, calls = routed
    task = start_test_download(w)
    first = calls[-1][1]
    assert first[first.index("--concurrent-fragments")+1] == "3"
    w.runner.line.emit("ERROR: connection timed out")
    w.runner.ended.emit(1, False)
    assert w.reconnect_timer.isActive()
    w.reconnect_timer.stop()
    w.start_attempt()
    second = calls[-1][1]
    assert second[-1] == first[-1] == URL
    assert second[second.index("--concurrent-fragments")+1] == "1"
    w.runner.line.emit("ERROR: connection timed out")
    w.runner.ended.emit(1, False)
    assert not w.reconnect_timer.isActive() and task.state == "失败"


def test_only_last_attempt_explains_failure(routed):
    w, _ = routed
    task = start_test_download(w)
    w.runner.line.emit("ERROR: HTTP Error 412: Precondition Failed")
    w.runner.ended.emit(1, False)
    assert task.state == "失败" and "412" in w.notice.text()
    w.tree.setCurrentItem(task.item)
    w.retry_selected()
    w.start_next()
    w.runner.line.emit("ERROR: HTTP Error 403: Forbidden")
    w.runner.ended.emit(1, False)
    assert task.state == "失败" and "412" not in w.notice.text()
    assert "412" in task.logs and "403" in task.logs
    assert not w.reconnect_timer.isActive()


def test_free_space_rechecked_at_start(routed, monkeypatch):
    from types import SimpleNamespace
    w, calls = routed
    w.parse()
    w.parser.line.emit('{"title":"容量","formats":[{"vcodec":"avc1","acodec":"aac","height":360,"filesize":210000000}]}')
    w.parser.ended.emit(0, False)
    monkeypatch.setattr(ui.shutil, "disk_usage", lambda _: SimpleNamespace(free=400000000))
    w.add_task()
    monkeypatch.setattr(ui.shutil, "disk_usage", lambda _: SimpleNamespace(free=100000000))
    w.start_next()
    assert w.tasks[0].state == "失败" and "磁盘空间不足" in w.notice.text()
    assert len(calls) == 1 and not w.reconnect_timer.isActive()
