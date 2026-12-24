"""Asynchronous QProcess with a Windows job: cancellation includes FFmpeg / Deno children."""
from __future__ import annotations

import ctypes
import os
import tempfile
from pathlib import Path
from ctypes import wintypes

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal


class WinJob:
    def __init__(self, pid: int):
        self.handle = None
        if os.name != "nt":
            return
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]
        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]
        class EXT(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        h = k.CreateJobObjectW(None, None)
        limits = EXT()
        limits.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        proc = k.OpenProcess(0x0100 | 0x0001, False, pid)
        ok = h and proc and k.SetInformationJobObject(h, 9, ctypes.byref(limits), ctypes.sizeof(limits)) and k.AssignProcessToJobObject(h, proc)
        if proc:
            k.CloseHandle(proc)
        if not ok:
            if h:
                k.CloseHandle(h)
            raise OSError("无法建立子进程管理组，请关闭其他下载器后重试。")
        self.handle, self.k = h, k

    def close(self):
        if self.handle:
            self.k.TerminateJobObject(self.handle, 1)
            self.k.CloseHandle(self.handle)
            self.handle = None


class Process(QObject):
    line = Signal(str)
    ended = Signal(int, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.p = QProcess(self)
        self.p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUTF8", "1")
        self.p.setProcessEnvironment(env)
        self.p.readyReadStandardOutput.connect(self.drain)
        self.p.started.connect(self.started)
        self.p.finished.connect(self.finished)
        self.p.errorOccurred.connect(self.error)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout)
        self.buffer = b""
        self.job = None
        self.cancelled = False
        self.done = False
        self.deadline = 0
        self.cookies = None
        self.cookie_file = None

    def start(self, program, args, timeout=0):
        if self.cookies:
            try:
                # yt-dlp writes its jar back. Never give it the user's original.
                with tempfile.NamedTemporaryFile(prefix="vd-session-", suffix=".txt", delete=False) as f:
                    self.cookie_file = Path(f.name)
                    f.write(self.cookies)
                args = ["--cookies", str(self.cookie_file), "--no-cache-dir", *args]
            except OSError:
                self.line.emit("ERROR: Cookie file creation failed")
                self.finished(-1)
                return
            finally:
                self.cookies = None
        self.deadline = timeout
        self.p.setProgram(str(program))
        self.p.setArguments([str(a) for a in args])
        self.p.start()
        if timeout:
            self.timer.start(timeout * 1000)

    def started(self):
        try:
            self.job = WinJob(int(self.p.processId()))
        except OSError as e:
            self.line.emit(str(e))
            self.p.kill()

    def drain(self):
        self.buffer += bytes(self.p.readAllStandardOutput())
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            self.line.emit(line.decode("utf-8", "replace").rstrip("\r"))
        if len(self.buffer) > 30_000_000:
            self.line.emit("解析输出过大，已停止。")
            self.cancel()

    def error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.line.emit("依赖程序无法启动：" + self.p.errorString())
            self.finished(-1)

    def finished(self, code, *_):
        if self.done:
            return
        self.done = True
        self.timer.stop()
        self.drain()
        if self.buffer:
            self.line.emit(self.buffer.decode("utf-8", "replace"))
            self.buffer = b""
        if self.job:
            self.job.close()
        self.remove_session()
        self.ended.emit(code, self.cancelled)

    def remove_session(self):
        if self.cookie_file:
            try:
                self.cookie_file.unlink(missing_ok=True)
                self.cookie_file = None
            except OSError:
                # A scanner may briefly hold a handle after yt-dlp exits.
                path = self.cookie_file
                def retry():
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass
                QTimer.singleShot(500, retry)

    def timeout(self):
        self.line.emit(f"处理超时（超过 {self.deadline} 秒），已停止相关子进程。")
        self.stop(False)

    def stop(self, cancelled=True):
        self.cancelled = cancelled
        if self.job:
            self.job.close()
        self.p.kill()

    def cancel(self):
        self.stop(True)

    def shutdown(self):
        self.cancel()
        self.p.waitForFinished(3000)
        self.remove_session()
