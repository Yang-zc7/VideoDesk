"""Run the real PowerShell startup control flow with a local tool stub; no network or platform claim."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication
from app.main import Window

ROOT = Path(__file__).resolve().parents[1]
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
POWERSHELL = Path(os.environ.get("WINDIR", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
TOOLS = ("yt-dlp.exe", "ffmpeg.exe", "ffprobe.exe", "deno.exe")


@pytest.fixture(scope="module")
def startup_stub(tmp_path_factory):
    if os.name != "nt" or not CSC.is_file() or not POWERSHELL.is_file():
        pytest.skip("需要 Windows PowerShell 5.1 和 .NET Framework 编译器")
    folder = tmp_path_factory.mktemp("startup-stub")
    source, exe = folder / "Stub.cs", folder / "python.exe"
    source.write_text('''using System;
using System.IO;
class Stub {
    static int Main(string[] args) {
        File.AppendAllText(Environment.GetEnvironmentVariable("VIDEODESK_STARTUP_TEST_LOG"), String.Join(" ", args) + "\\n");
        if (args.Length == 1 && args[0].Replace('\\\\', '/') == "scripts/prepare.py") {
            if (Environment.GetEnvironmentVariable("VIDEODESK_STARTUP_TEST_FAIL") == "1") return 23;
            Directory.CreateDirectory("bin");
            foreach (string tool in new [] {"yt-dlp.exe", "ffmpeg.exe", "ffprobe.exe", "deno.exe"})
                File.WriteAllText(Path.Combine("bin", tool), "control-flow test fixture");
        }
        return 0;
    }
}''', encoding="utf-8")
    subprocess.run([str(CSC), "/nologo", "/target:exe", "/out:" + str(exe), str(source)],
                   capture_output=True, check=True, timeout=20)
    return exe


def run_startup(tmp_path, stub, case, fail=False):
    folder = tmp_path / "中文 空格源码"
    scripts = folder / ".venv/Scripts"
    scripts.mkdir(parents=True)
    shutil.copy2(stub, scripts / "python.exe")
    shutil.copy2(ROOT / "start-dev.ps1", folder / "start-dev.ps1")
    if case != "no_manifest":
        (folder / "dependencies.json").write_text("[]", encoding="utf-8")
    if case != "manifest_only":
        (folder / "bin").mkdir()
        for tool in TOOLS:
            if case == "missing_deno" and tool == "deno.exe":
                continue
            (folder / "bin" / tool).write_bytes(b"test fixture")
    log = tmp_path / "calls.log"
    env = os.environ.copy()
    env["VIDEODESK_STARTUP_TEST_LOG"] = str(log)
    env["VIDEODESK_STARTUP_TEST_FAIL"] = "1" if fail else "0"
    result = subprocess.run([str(POWERSHELL), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                             "-File", str(folder / "start-dev.ps1")], env=env, capture_output=True, timeout=30)
    return result, log.read_text("utf-8-sig").splitlines(), folder


@pytest.mark.parametrize("case,prepare", [("manifest_only", True), ("missing_deno", True),
                                         ("complete", False), ("no_manifest", True)])
def test_startup_prepares_when_tools_are_missing(tmp_path, startup_stub, case, prepare):
    result, calls, folder = run_startup(tmp_path, startup_stub, case)
    assert result.returncode == 0, result.stderr
    assert ("scripts\\prepare.py" in calls) is prepare
    assert calls[-1] == "run.py"
    assert all((folder / "bin" / tool).is_file() for tool in TOOLS)


def test_startup_does_not_launch_after_prepare_failure(tmp_path, startup_stub):
    result, calls, _ = run_startup(tmp_path, startup_stub, "manifest_only", fail=True)
    assert result.returncode != 0
    assert "scripts\\prepare.py" in calls
    assert "run.py" not in calls


def test_source_window_loads_approved_icon():
    app = QApplication.instance() or QApplication([])
    window = Window()
    try:
        assert not window.windowIcon().isNull()
        assert not window.windowIcon().pixmap(32, 32).isNull()
        assert (ROOT / "assets/app.ico").is_file()
    finally:
        window.closing = True
        window.version_process.shutdown()
        window.close()
        app.processEvents()
