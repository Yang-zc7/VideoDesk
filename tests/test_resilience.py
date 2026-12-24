import ctypes
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication
from app import main as ui
from app import updater
from app.core import bundled, dependencies
from app.process import Process


def spin(app, pred, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if pred():
            return
        time.sleep(.01)
    raise AssertionError("等待超时")


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object")
def test_cancel_terminates_child_process(tmp_path):
    app = QApplication.instance() or QApplication([])
    marker = tmp_path / "child.pid"
    code = "import subprocess,time,pathlib,sys; time.sleep(.5); p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(120)']); pathlib.Path(sys.argv[1]).write_text(str(p.pid)); time.sleep(120)"
    p = Process()
    p.start(sys.executable, ["-c", code, str(marker)])
    spin(app, marker.exists)
    pid = int(marker.read_text())
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k.OpenProcess(0x100000, 0, pid)
    assert handle
    p.cancel()
    spin(app, lambda: p.done)
    assert k.WaitForSingleObject(handle, 3000) == 0, "下载子进程仍在运行"
    k.CloseHandle(handle)


@pytest.mark.skipif(bool(dependencies()), reason="需要真实引擎")
def test_multiple_links_require_inline_confirmation_and_credential_free():
    # Opening and dismissing the batch panel must not start requests.
    from unittest.mock import patch
    app = QApplication.instance() or QApplication([])
    w = ui.Window()
    w.input.setPlainText("https://one.test/1 https://two.test/2")
    with patch.object(ui.QInputDialog, "getItem", return_value=("", False)) as dialog:
        w.parse()
        assert not dialog.called and w.parser is None
        assert not w.batch.isHidden() and w.batch.urls == ["https://one.test/1", "https://two.test/2"]
        w.batch_btn.click()
        assert w.batch.isHidden() and not w.tasks and w.parser is None
    assert not any(x in " ".join(ui.engine_args()) for x in ("--cookies", "--cookies-from-browser", "--username", "--password"))
    w.closing = True
    w.version_process.shutdown()
    w.close()
    app.processEvents()


def test_update_checksum_failure_retains_existing_engine(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    folder = tmp_path / "engine"
    folder.mkdir()
    old = folder / "yt-dlp.exe"
    old.write_bytes(b"existing engine")
    class Response(io.BytesIO):
        def __init__(self, content, url):
            super().__init__(content)
            self.url = url
            self.headers = {"Content-Length": str(len(content))}
    def fake_request(url):
        if url.endswith("/latest"):
            return Response(b"", "https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.06")
        if url.endswith("SHA2-256SUMS"):
            return Response(("0" * 64 + "  yt-dlp.exe\n").encode(), url)
        return Response(b"corrupt download", url)
    monkeypatch.setattr(updater, "DATA", tmp_path)
    monkeypatch.setattr(updater, "request", fake_request)
    worker = updater.EngineUpdate("old", True)
    result = []
    worker.result.connect(lambda success, text: result.append((success, text)))
    worker.run()
    assert result and not result[0][0]
    assert "校验失败" in result[0][1]
    assert old.read_bytes() == b"existing engine"
    assert list(folder.iterdir()) == [old]


@pytest.mark.skipif(bool(dependencies()), reason="需要真实引擎")
@pytest.mark.parametrize("fault", ["disk", "permission"])
def test_storage_errors_do_not_add_task(tmp_path, monkeypatch, fault):
    from collections import namedtuple
    app = QApplication.instance() or QApplication([])
    w = ui.Window()
    w.info = {"title": "测试"}
    w.parsed_url = "https://test.invalid/video"
    w.directory.setText(str(tmp_path))
    if fault == "disk":
        usage = namedtuple("usage", "total used free")
        monkeypatch.setattr(ui.shutil, "disk_usage", lambda _: usage(100, 100, 0))
    else:
        original = Path.open
        def denied(path, *a, **kw):
            if path.name.startswith(".videodesk-write-"):
                raise PermissionError("Permission denied")
            return original(path, *a, **kw)
        monkeypatch.setattr(Path, "open", denied)
    w.add_task()
    assert not w.tasks
    assert ("不足" if fault == "disk" else "权限") in w.notice.text()
    w.closing = True
    w.version_process.shutdown()
    w.close()
    app.processEvents()
