from __future__ import annotations

import json
import os
import shutil
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, QSize, QLockFile
from PySide6.QtGui import QDesktopServices, QFont, QPixmap, QIcon
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPlainTextEdit, QLineEdit, QFileDialog, QComboBox, QGroupBox, QTreeWidget,
    QTreeWidgetItem, QHeaderView, QProgressBar, QTabWidget, QMessageBox, QToolButton,
    QInputDialog, QAbstractItemView, QScrollArea)

from app.core import (APP_NAME, VERSION, DATA, ROOT, links, safe_name, redact, explain, video_selector,
    Quality, quality_options, summarize, read_json, atomic_json, bundled, dependencies, engine_args, publish_file,
    check_streams, task_key, bili_video_url, route_args, route_failure, workspace_bytes,
    transient_download_error, missing_fragment, VIDEO_SORT)
from app.process import Process
from app.motion import PressButton
from app.updater import EngineUpdate


@dataclass
class Task:
    title: str
    url: str
    mode: str
    quality: Quality | None
    directory: str
    identity: str
    direct: bool = False
    automatic: bool = False
    uid: str = field(default_factory=lambda: uuid.uuid4().hex)
    state: str = "等待"
    logs: str = ""
    attempt_log: str = ""
    reconnected: bool = False
    required_space: int = 0
    track: str = ""
    final: str = ""
    stage: str = ""
    item: object = None
    bar: object = None


def button(text, slot):
    b = PressButton(text)
    b.clicked.connect(slot)
    return b


def check_space(directory, required, stage=None):
    free = shutil.disk_usage(directory).free
    if stage and free < required:
        # Completed streams and resumable partial files already occupy space.
        reserved = sum(f.stat().st_size for f in Path(stage).glob("media.*")
                       if f.is_file() and not f.is_symlink() and not f.name.endswith(".ytdl"))
        required = max(64 * 1024 * 1024, required - reserved)
    if free < required:
        raise ValueError(f"磁盘空间不足。预计需要 {required / 1048576:.0f} MiB，"
                         f"当前可用 {free / 1048576:.0f} MiB。请清理磁盘或更换保存目录。")


def plain(text=""):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(ROOT / "assets" / "app.ico")))
        self.resize(1060, 830)
        self.setMinimumSize(760, 480)
        self.config = read_json(DATA / "settings.json", {})
        self.records = read_json(DATA / "history.json", [])
        self.tasks: list[Task] = []
        self.active = None
        self.runner = None
        self.reconnect_timer = QTimer(self)
        self.reconnect_timer.setSingleShot(True)
        self.reconnect_timer.timeout.connect(self.start_attempt)
        self.parser = None
        self.info = None
        self.parsed_url = ""
        self.parse_direct = False
        self.parse_bili = False
        self.parse_log = ""
        self.parse_json = None
        self.updater = None
        self.closing = False
        self.engine_version = "读取中"
        self.network = QNetworkAccessManager(self)
        self.cover_reply = None
        self.build_ui()
        self.input.textChanged.connect(self.invalidate_result)
        self.load_history()
        self.check_dependencies()
        self.version_process = Process(self)
        self.version_process.line.connect(self.version_line)
        self.version_process.start(bundled("yt-dlp.exe"), ["--version"], 20)

    def build_ui(self):
        from app.white_ui import build_ui
        build_ui(self)

    def say(self, text):
        self.notice.setText(text)
        self.notice.setProperty("error", any(word in text for word in ("失败", "无效", "无法", "不足", "缺少")))
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        feedback = {"解析成功。请选择视频或音频，再加入队列。": "解析成功，请选格式",
                    "任务已加入队列，默认依次下载。": "已加入下载队列",
                    "等待任务已移除。": "已移除等待任务"}
        if text in feedback:
            self.toast.display(feedback[text])
        elif text.startswith("已保存（"):
            self.toast.display("下载完成，文件已校验并保存")

    def message(self, title, text, question=False):
        msg = QMessageBox(self)
        msg.setWindowTitle(title)
        msg.setTextFormat(Qt.TextFormat.PlainText)
        msg.setText(text)
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No if question else QMessageBox.StandardButton.Ok)
        if question:
            msg.setDefaultButton(QMessageBox.StandardButton.No)
        return msg.exec() == QMessageBox.StandardButton.Yes

    def check_dependencies(self):
        missing = dependencies()
        if missing:
            self.say("缺少下载依赖：" + "、".join(missing) + "。请重新解压完整软件包，或在源码目录运行准备依赖脚本。")
        self.parse_btn.setEnabled(not missing)
        return not missing

    def version_line(self, line):
        if line.strip() and len(line.strip()) < 80:
            self.engine_version = redact(line.strip())
            self.version_label.setText(f"软件版本：{VERSION}　｜　解析引擎：{self.engine_version}")

    def save_settings(self):
        try:
            self.config.update(directory=self.directory.text(),
                               bili_direct=self.bili_switch.isChecked(),
                               show_logs=self.log_toggle.isChecked(),
                               reduced_motion=self.reduced_switch.isChecked())
            atomic_json(DATA / "settings.json", self.config)
        except OSError as e:
            self.say("设置无法保存：" + explain(str(e)))

    def choose_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "选择下载保存目录", self.directory.text())
        if directory:
            self.directory.setText(directory)
            self.save_settings()

    def clear_input(self):
        self.input.clear()
        self.invalidate_result()

    def invalidate_result(self):
        if self.parser:
            self.cancel_parse()
        self.info = None
        self.add_btn.setEnabled(False)
        self.title.setText("解析后显示视频信息")
        self.meta.setText("作者、时长与来源以解析结果为准")
        self.cover.clear()
        self.cover.setText("暂无封面")
        self.quality.clear()
        update_mode(self)
        self.info_box.hide()

    def parse(self):
        if self.parser or self.updater or not self.check_dependencies():
            return
        urls = links(self.input.toPlainText())
        if not urls:
            self.say("链接无效，请粘贴以 http:// 或 https:// 开头的视频链接。")
            return
        url = urls[0]
        if len(urls) > 1:
            # Display hosts and an ordinal only, avoiding accidental token exposure in dialogs.
            from urllib.parse import urlsplit
            labels = [f"第 {i+1} 个 · {urlsplit(u).hostname} · {redact(u)}" for i, u in enumerate(urls)]
            selected, ok = QInputDialog.getItem(self, "检测到多个链接", "请选择本次要解析的链接（按原文出现顺序）：", labels, 0, False)
            if not ok:
                return
            url = urls[labels.index(selected)]
        self.invalidate_result()
        bili = bili_video_url(url)
        self.parsed_url = bili or url
        self.parse_bili = bool(bili)
        self.parse_direct = self.parse_bili and self.bili_switch.isChecked()
        self.tree.setCurrentItem(None)
        self.title.setText("正在获取视频信息…")
        self.meta.setText("")
        self.cover.clear()
        self.cover.setText("暂无封面")
        self.parse_json = None
        self.parse_log = ""
        self.parse_btn.setEnabled(False)
        self.parse_cancel.setEnabled(True)
        self.parse_deadline = time.monotonic() + 90
        self.begin_parse()

    def begin_parse(self):
        self.parse_json = None
        self.attempt_log = ""
        if self.parse_bili:
            route = "IPv4 直连" if self.parse_direct else "系统网络"
            self.parse_log += f"B 站解析使用{route}。\n"
            self.say(f"正在通过{route}解析 B 站视频，可随时取消…")
        else:
            self.say("正在解析，最长等待 90 秒，可随时取消…")
        self.parser = Process(self)
        self.parser.line.connect(self.parse_line)
        self.parser.ended.connect(self.parse_done)
        timeout = 25 if self.parse_direct else max(1, round(self.parse_deadline - time.monotonic()))
        args = engine_args() + route_args(self.parse_direct)
        self.parser.start(bundled("yt-dlp.exe"), args + ["-S", VIDEO_SORT, "--dump-single-json", "--skip-download", "--", self.parsed_url], timeout)

    def parse_line(self, line):
        if line.startswith("{"):
            try:
                self.parse_json = json.loads(line)
                return
            except ValueError:
                pass
        safe = redact(line) + "\n"
        self.parse_log = (self.parse_log + safe)[-16000:]
        self.attempt_log = (self.attempt_log + safe)[-16000:]

    def parse_done(self, code, cancelled):
        old = self.parser
        self.parser = None
        if old:
            old.deleteLater()
        if (not self.closing and not cancelled and self.parse_direct and code != 0
                and route_failure(self.attempt_log) and time.monotonic() < self.parse_deadline - 1):
            self.parse_direct = False
            self.parse_log += "直连未成功，改用系统网络重试一次。\n"
            self.begin_parse()
            return
        self.parse_btn.setEnabled(not dependencies())
        self.parse_cancel.setEnabled(False)
        if self.closing:
            return
        if cancelled:
            self.say("解析已取消。")
        elif code != 0 or not self.parse_json:
            reason = explain(self.attempt_log)
            if self.parse_bili and "412" in reason:
                reason = "B 站拒绝了当前请求（HTTP 412）。" + (
                    "请检查网络或稍后再试。" if self.bili_switch.isChecked()
                    else "可在设置中开启“B 站优先直连”后重试。")
            self.say("解析失败：" + reason)
        else:
            try:
                self.info = summarize(self.parse_json)
            except ValueError as e:
                self.say(str(e))
                self.show_logs()
                return
            self.title.setText(self.info.get("title") or "未命名视频")
            duration = self.info.get("duration")
            duration_text = f"{int(duration)//60}:{int(duration)%60:02d}" if duration is not None else "未知"
            self.meta.setText(f"作者：{self.info.get('uploader') or self.info.get('creator') or '未知'}　｜　时长：{duration_text}　｜　来源：{self.info.get('extractor') or '未知'}")
            self.quality.set_options(quality_options(self.info))
            update_mode(self)
            self.info_box.show()
            self.result_reveal.play()
            self.add_btn.setEnabled(True)
            self.say("解析成功。请选择视频或音频，再加入队列。")
            self.fetch_cover(self.info.get("thumbnail"))
        self.parse_json = None
        self.show_logs()

    def cancel_parse(self):
        if self.parser:
            self.parser.cancel()

    def fetch_cover(self, url):
        self.cover.clear()
        self.cover.setText("暂无封面")
        if self.cover_reply:
            self.cover_reply.abort()
        if not url or QUrl(url).scheme() not in ("https", "http"):
            return
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(10000)
        reply = self.network.get(request)
        self.cover_reply = reply
        chunks = bytearray()
        def receive():
            chunks.extend(bytes(reply.readAll()))
            if len(chunks) > 5_000_000:
                reply.abort()
        def finished():
            receive()
            if self.cover_reply is reply and len(chunks) <= 5_000_000:
                pix = QPixmap()
                if pix.loadFromData(bytes(chunks)):
                    self.cover.setPixmap(pix.scaled(self.cover.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                    if not self.result_reveal.isEnabled():
                        self.cover_reveal.play()
                self.cover_reply = None
            reply.deleteLater()
        reply.readyRead.connect(receive)
        reply.finished.connect(finished)

    def add_task(self):
        if not self.info or self.updater:
            return
        directory = Path(self.directory.text()).expanduser()
        mode = self.mode.currentData()
        quality = self.quality.resolved() if mode == "video" else None
        required = workspace_bytes(self.info, mode, quality)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            if len(str(directory.resolve())) > 140:
                raise ValueError("保存目录路径过长，请选择更短的路径（140 个字符以内）。")
            test = directory / f".videodesk-write-{uuid.uuid4().hex}"
            with test.open("xb"):
                pass
            test.unlink()
            check_space(directory, required)
        except (OSError, ValueError) as e:
            self.say(str(e) if isinstance(e, ValueError) else explain(str(e)))
            return
        directory = str(directory.resolve())
        key = task_key(self.parsed_url, mode, video_selector(quality) if mode == "video" else None, directory)
        if any(t.identity == key and t.state in ("等待", "下载", "合并", "转换", "校验") for t in self.tasks):
            self.say("相同下载任务已在队列中，无需重复添加。")
            return
        task = Task(self.info.get("title") or "未命名视频", self.parsed_url, mode, quality, directory, key,
                    direct=self.parse_direct, required_space=required,
                    automatic=mode == "video" and self.quality.currentData() is None)
        task.stage = str(Path(directory) / ".videodesk-temp" / task.uid)
        task.item = QTreeWidgetItem([task.title, {"video": "完整视频", "audio": "原始音频", "mp3": "MP3"}[mode], "等待", "", "", ""])
        task.item.setData(0, Qt.ItemDataRole.UserRole, task.uid)
        self.tree.addTopLevelItem(task.item)
        task.bar = QProgressBar()
        task.bar.setRange(0, 100)
        task.bar.setValue(0)
        self.tree.setItemWidget(task.item, 3, task.bar)
        self.tasks.append(task)
        self.tree.setCurrentItem(task.item)
        self.save_settings()
        self.say("任务已加入队列，默认依次下载。")
        QTimer.singleShot(0, self.start_next)

    def set_state(self, task, state):
        self.status_painter.transition(task.item, task.state, state)
        task.state = state
        task.item.setText(2, state)
        if state in ("合并", "转换", "校验"):
            task.bar.setRange(0, 0)
            task.item.setText(4, "")
            task.item.setText(5, "")

    def start_next(self):
        if self.active or self.closing or self.updater:
            return
        task = next((t for t in self.tasks if t.state == "等待"), None)
        if not task:
            return
        self.active = task
        self.set_state(task, "下载")
        task.reconnected = False
        self.start_attempt()

    def start_attempt(self):
        task = self.active
        if not task or self.closing or self.runner:
            return
        task.attempt_log = ""
        task.track = ""
        task.final = ""
        task.bar.setRange(0, 100)
        task.bar.setValue(0)
        task.bar.setFormat("%p%")
        try:
            Path(task.stage).mkdir(parents=True, exist_ok=True)
            check_space(task.directory, task.required_space, task.stage)
            atomic_json(Path(task.stage) / "owner.json", {"application": "VideoDesk", "id": Path(task.stage).name})
        except ValueError as e:
            self.fail_task(str(e))
            return
        except OSError as e:
            self.fail_task(explain(str(e)), str(e))
            return
        args = engine_args() + route_args(task.direct) + ["--newline", "--progress", "--continue", "--no-overwrites", "--no-simulate",
            "--abort-on-unavailable-fragments", "--concurrent-fragments", "1" if task.reconnected else "3",
            "--progress-template", "download:VDPROGRESS:%(progress)j",
            "--progress-template", "postprocess:VDPOST:%(progress)j",
            "--print", "after_move:VDFINAL:%(filepath)j", "--windows-filenames",
            "--output", str(Path(task.stage) / "media.%(ext)s"), "--match-filter", "!is_live"]
        if task.mode == "video":
            args += ["-f", video_selector(task.quality), "-S", VIDEO_SORT, "--merge-output-format", "mp4/mkv", "--remux-video", "mp4>mp4/m4v>mp4/mov>mkv/flv>mkv/webm>mkv/ogg>mkv"]
        else:
            args += ["-f", "ba/b[acodec!=?none]", "-x", "--audio-format", "mp3" if task.mode == "mp3" else "best"]
            if task.mode == "mp3":
                args += ["--audio-quality", "0"]
        self.runner = Process(self)
        self.runner.line.connect(self.download_line)
        self.runner.ended.connect(self.download_done)
        self.runner.start(bundled("yt-dlp.exe"), args + ["--", task.url])

    def append_log(self, task, line):
        task.logs = (task.logs + redact(line) + "\n")[-16000:]
        self.show_logs()

    def download_line(self, line):
        task = self.active
        if not task:
            return
        if line.startswith("VDPROGRESS:"):
            try:
                data = json.loads(line.split(":", 1)[1])
                fmt = data.get("info_dict") or {}
                if data.get("status") == "finished":
                    task.track = ""
                elif fmt.get("vcodec") == "none":
                    task.track = "音频"
                elif fmt.get("acodec") == "none":
                    task.track = "视频"
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                done = data.get("downloaded_bytes")
                if total and done is not None:
                    task.bar.setRange(0, 100)
                    task.bar.setValue(min(100, int(done * 100 / total)))
                else:
                    task.bar.setRange(0, 0)
                speed, eta = data.get("speed"), data.get("eta")
                task.item.setText(4, f"{speed / 1048576:.2f} MB/s" if isinstance(speed, (int, float)) else "")
                task.item.setText(5, f"{int(eta)} 秒" if isinstance(eta, (int, float)) else "")
            except (ValueError, TypeError):
                pass
        elif line.startswith("VDFINAL:"):
            try:
                task.final = json.loads(line.split(":", 1)[1])
            except ValueError:
                self.append_log(task, "最终文件路径读取失败。")
        elif line.startswith("VDPOST:") or line.startswith(("[Merger]", "[ExtractAudio]", "[VideoRemuxer]")):
            self.set_state(task, "转换" if task.mode == "mp3" else "合并" if task.mode == "video" else "转换")
            if not line.startswith("VDPOST:"):
                self.append_log(task, line)
        else:
            task.attempt_log = (task.attempt_log + redact(line) + "\n")[-16000:]
            self.append_log(task, line)

    def download_done(self, code, cancelled):
        old = self.runner
        self.runner = None
        if old:
            old.deleteLater()
        task = self.active
        if not task:
            return
        if cancelled:
            self.finish_task("已取消", "临时文件已保留，可重试或在设置中清理。")
            return
        if code != 0:
            reason = explain(task.attempt_log)
            if task.track and task.state == "下载":
                reason = f"{task.track}下载失败。{reason}"
            if (not self.closing and not task.reconnected and task.state == "下载"
                    and transient_download_error(task.attempt_log)):
                task.reconnected = True
                task.bar.setFormat("准备重连")
                task.item.setText(4, "")
                task.item.setText(5, "")
                note = reason + " 正在重新获取下载地址，仅自动重试一次。"
                self.append_log(task, note)
                self.say(note)
                self.reconnect_timer.start(1500)
                return
            self.fail_task(reason)
            return
        path = Path(task.final)
        try:
            path = path.resolve()
            if not task.final or path.parent != Path(task.stage).resolve() or not path.is_file() or path.stat().st_size == 0:
                raise ValueError("没有生成可校验的最终文件，未标记完成。")
        except (OSError, ValueError) as e:
            self.fail_task(str(e))
            return
        self.set_state(task, "校验")
        self.probe_output = ""
        self.runner = Process(self)
        self.runner.line.connect(lambda line: setattr(self, "probe_output", (self.probe_output + line + "\n")[-2_000_000:]))
        self.runner.ended.connect(self.probe_done)
        self.runner.start(bundled("ffprobe.exe"), ["-v", "error", "-show_streams", "-show_format", "-of", "json", "--", str(path)], 45)

    def probe_done(self, code, cancelled):
        old = self.runner
        self.runner = None
        if old:
            old.deleteLater()
        task = self.active
        if not task:
            return
        if cancelled:
            self.finish_task("已取消", "最终文件仍在临时目录，重试可重新校验。")
            return
        try:
            if code != 0:
                raise ValueError("最终文件校验失败：" + redact(self.probe_output))
            probe = json.loads(self.probe_output)
            check_streams(probe, task.mode)
            detail = ""
            if task.mode == "video":
                stream = next(s for s in probe["streams"] if s.get("codec_type") == "video"
                              and not s.get("disposition", {}).get("attached_pic"))
                width, height = stream.get("width"), stream.get("height")
                if not width or not height:
                    raise ValueError("无法确认成品分辨率。")
                detail = f"实际 {width} × {height}。"
                choice = task.quality
                if choice and (height != choice.height or (choice.width and width != choice.width)):
                    if not task.automatic:
                        raise ValueError(detail + "与所选画质不符，请重新解析。")
                    detail = f"来源标注 {choice.name}，" + detail
                if choice and choice.mp4 and (Path(task.final).suffix.lower() != ".mp4" or
                                   "mp4" not in probe.get("format", {}).get("format_name", "").split(",")):
                    raise ValueError("输出格式与所选 MP4 不符，请重新解析。")
            result = publish_file(Path(task.final), Path(task.directory), task.title)
            task.final = str(result)
        except (OSError, ValueError) as e:
            self.fail_task("最终文件校验或保存失败：" + str(e))
            return
        try:
            shutil.rmtree(task.stage)
        except OSError:
            self.append_log(task, "文件已保存，但临时目录清理失败，可在设置中清理。")
        self.finish_task("完成", detail + f"已保存（{Path(task.final).suffix[1:].upper()}）：" + task.final)

    def fail_task(self, reason, detail=""):
        if self.active:
            if detail:
                self.append_log(self.active, detail)
            self.finish_task("失败", reason + " 临时文件已保留，可重试或清理。")

    def finish_task(self, state, message):
        task = self.active
        self.set_state(task, state)
        task.bar.setRange(0, 100)
        task.bar.setValue(100 if state == "完成" else 0)
        task.bar.setFormat("100%" if state == "完成" else state)
        task.item.setText(4, "")
        task.item.setText(5, "")
        task.item.setToolTip(2, redact(message))
        self.append_log(task, message)
        self.say(message)
        self.records.insert(0, {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "title": task.title,
            "state": state, "path": task.final if state == "完成" else "", "directory": task.directory})
        self.records = self.records[:1000]
        try:
            atomic_json(DATA / "history.json", self.records)
        except OSError as e:
            self.append_log(task, "记录保存失败：" + explain(str(e)))
        self.load_history()
        self.active = None
        if self.info:
            self.space_line.set_path(self.directory.text())
        QTimer.singleShot(0, self.start_next)

    def selected_task(self):
        item = self.tree.currentItem()
        return next((t for t in self.tasks if item and t.uid == item.data(0, Qt.ItemDataRole.UserRole)), None)

    def cancel_selected(self):
        task = self.selected_task()
        if not task:
            return
        if task is self.active and self.runner:
            self.runner.cancel()
        elif task is self.active and self.reconnect_timer.isActive():
            self.reconnect_timer.stop()
            self.finish_task("已取消", "已取消重连，保留可续传的临时文件。")
        elif task.state == "等待":
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(task.item))
            self.tasks.remove(task)
            self.say("等待任务已移除。")

    def retry_selected(self):
        task = self.selected_task()
        if task and task.state in ("失败", "已取消"):
            if any(t is not task and t.identity == task.identity and t.state in ("等待", "下载", "合并", "转换", "校验") for t in self.tasks):
                self.say("相同任务已在队列中。")
                return
            self.set_state(task, "等待")
            task.bar.setFormat("%p%")
            task.bar.setValue(0)
            if missing_fragment(task.attempt_log):
                # A concurrent fragment failure can leave an invalid resume offset.
                task.stage = str(Path(task.directory) / ".videodesk-temp" / uuid.uuid4().hex)
                self.append_log(task, "上次分片缺失，已换用新临时目录重新下载。")
            else:
                self.append_log(task, "用户重试：复用可用的临时文件。")
            QTimer.singleShot(0, self.start_next)

    def show_logs(self):
        task = self.selected_task()
        self.logs.setPlainText(task.logs if task else self.parse_log)
        bar = self.logs.verticalScrollBar()
        bar.setValue(bar.maximum())

    def toggle_logs(self, checked):
        self.logs.setVisible(checked)
        self.copy_log.setVisible(checked)
        self.log_toggle.setText("收起详细日志" if checked else "展开详细日志")
        self.show_logs()

    def open_selected(self):
        task = self.selected_task()
        if task:
            path = Path(task.final).parent if task.state == "完成" else Path(task.directory)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def load_history(self):
        self.history_tree.clear()
        for record in self.records:
            self.history_tree.addTopLevelItem(QTreeWidgetItem([record.get("time", ""), record.get("title", ""), record.get("state", ""), record.get("path", "")]))

    def open_history(self):
        item = self.history_tree.currentItem()
        if item and item.text(3):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(item.text(3)).parent)))

    def clear_history(self):
        if self.message("清空下载记录", "清空本地记录？已下载的文件不会删除。", True):
            try:
                atomic_json(DATA / "history.json", [])
                self.records = []
                self.load_history()
            except OSError as e:
                self.say(explain(str(e)))

    def clean_temp(self):
        if self.active or any(t.state == "等待" for t in self.tasks):
            self.message("暂时无法清理", "请先取消或完成当前目录下的所有下载任务。")
            return
        root = Path(self.directory.text()).resolve() / ".videodesk-temp"
        if root.is_symlink() or root.is_junction() or not root.exists():
            self.message("临时文件", "当前目录没有可清理的临时文件。")
            return
        if not self.message("清理临时文件", f"清理 {root} 下由本软件下载的临时文件？清理后无法复用这些文件续传。", True):
            return
        count = 0
        try:
            for child in root.iterdir():
                if child.is_symlink() or child.is_junction() or not child.is_dir() or child.resolve().parent != root.resolve():
                    continue
                marker = read_json(child / "owner.json", {})
                if marker.get("application") == "VideoDesk" and marker.get("id") == child.name:
                    shutil.rmtree(child)
                    count += 1
            self.message("清理完成", f"已清理 {count} 个任务的临时文件。")
        except OSError as e:
            self.message("清理失败", explain(str(e)))

    def update_engine(self, install):
        if self.active or self.parser or self.updater or any(t.state == "等待" for t in self.tasks):
            self.message("请稍后更新", "请等待解析和下载队列结束后再更新引擎。")
            return
        self.check_btn.setEnabled(False)
        self.update_btn.setEnabled(False)
        self.parse_btn.setEnabled(False)
        self.add_btn.setEnabled(False)
        self.updater = EngineUpdate(self.engine_version, install, self)
        self.updater.message.connect(self.update_label.setText)
        self.updater.result.connect(self.update_result)
        self.updater.finished.connect(self.update_finished)
        self.updater.start()

    def update_result(self, success, message):
        self.update_label.setText(message)
        if success and "已更新到" in message:
            self.engine_version = message.split("已更新到 ")[1].split("（")[0]
            self.version_label.setText(f"软件版本：{VERSION}　｜　解析引擎：{self.engine_version}")

    def update_finished(self):
        old = self.updater
        self.updater = None
        if old:
            old.deleteLater()
        self.check_btn.setEnabled(True)
        self.update_btn.setEnabled(True)
        self.parse_btn.setEnabled(not dependencies())
        self.add_btn.setEnabled(self.info is not None)

    def closeEvent(self, event):
        if self.updater and self.updater.isRunning():
            self.updater.requestInterruption()
            self.message("正在停止更新", "更新正在停止，请稍后关闭窗口。原有引擎会保留。")
            event.ignore()
            return
        if self.active or self.parser or any(t.state == "等待" for t in self.tasks):
            if not self.message("退出软件", "退出会取消解析和未完成任务，并结束相关子进程。临时文件将保留；下次打开不自动恢复队列。是否退出？", True):
                event.ignore()
                return
        self.closing = True
        self.reconnect_timer.stop()
        for process in (self.runner, self.parser, self.version_process):
            if process and not process.done:
                process.shutdown()
        if self.cover_reply:
            self.cover_reply.abort()
        self.save_settings()
        event.accept()


from app.white_ui import STYLE, update_mode



def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("VideoDesk")
    app.setWindowIcon(QIcon(str(ROOT / "assets" / "app.ico")))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    DATA.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(DATA / "application.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, APP_NAME, "软件已在运行，请切换到已打开的窗口。")
        return 0
    window = Window()
    screen = app.primaryScreen()
    if screen:
        area = screen.availableGeometry()
        window.resize(min(1120, max(760, area.width() - 50)), min(860, max(480, area.height() - 70)))
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
