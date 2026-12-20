from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from app.core import DATA, redact

OFFICIAL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"


def request(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "VideoDesk/1.0"}), timeout=20)


class EngineUpdate(QThread):
    message = Signal(str)
    result = Signal(bool, str)

    def __init__(self, current, install=False, parent=None):
        super().__init__(parent)
        self.current, self.install = current, install

    def run(self):
        temp = None
        try:
            self.message.emit("正在检查官方发布…")
            with request("https://github.com/yt-dlp/yt-dlp/releases/latest") as r:
                release = r.url.rstrip("/").rsplit("/", 1)[1]
            if not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}(?:\.\d+)?", release):
                raise ValueError("官方版本号无法识别。")
            with request(f"https://github.com/yt-dlp/yt-dlp/releases/download/{release}/SHA2-256SUMS") as r:
                sums = r.read(200_000).decode("utf-8")
            match = re.search(r"(?m)^([a-fA-F0-9]{64})\s+\*?yt-dlp\.exe\s*$", sums)
            if not match:
                raise ValueError("官方校验文件中未找到 Windows 引擎，更新已停止。")
            if not self.install:
                self.result.emit(True, f"官方最新版本：{release}；当前版本：{self.current}。" + ("已是该版本。" if release == self.current else "可点击“下载并更新引擎”。"))
                return
            folder = DATA / "engine"
            folder.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(suffix=".exe", prefix="engine-", dir=folder)
            os.close(fd)
            temp = Path(name)
            sha, count = hashlib.sha256(), 0
            # Pin to the exact release from the checksum redirect, avoiding latest-release races.
            with request(f"https://github.com/yt-dlp/yt-dlp/releases/download/{release}/yt-dlp.exe") as r, temp.open("wb") as f:
                size = int(r.headers.get("Content-Length", "0"))
                while block := r.read(256 * 1024):
                    if self.isInterruptionRequested():
                        raise ValueError("更新已取消；原有引擎已保留。")
                    count += len(block)
                    if count > 150_000_000:
                        raise ValueError("更新文件大小异常。")
                    f.write(block)
                    sha.update(block)
                    self.message.emit(f"正在下载引擎：{count / 1048576:.1f} MB" + (f" / {size / 1048576:.1f} MB" if size else ""))
            if sha.hexdigest() != match[1].lower():
                raise ValueError("SHA-256 校验失败，原有引擎已保留。")
            version = subprocess.check_output([str(temp), "--version"], timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).decode().strip()
            if version != release:
                raise ValueError("下载引擎的版本验证失败，原有引擎已保留。")
            os.replace(temp, folder / "yt-dlp.exe")
            temp = None
            self.result.emit(True, f"引擎已更新到 {version}（官方 SHA-256 校验通过）。")
        except Exception as e:
            self.result.emit(False, "检查／更新失败，原有引擎保持可用。\n" + redact(str(e)))
        finally:
            if temp:
                temp.unlink(missing_ok=True)
