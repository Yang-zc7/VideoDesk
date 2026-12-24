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
from app import remember
from app.process import Process
from app.cookie_picker import choose_cookie_file
from app.sites import CookieError, SITES, douyin_link, douyin_post, kuaishou_link, normalize, read_cookies, site_for, youtube_video
from app.core import needs_session, site_args, last_error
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
    public_media: dict | None = field(default=None, repr=False)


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
        self.session_site = self.session_data = None
        self.sessions = {}
        self.saved_sites = set()
        self.recent_post = None
        self.recent_timer = QTimer(self)
        self.recent_timer.setSingleShot(True)
        self.recent_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.recent_timer.timeout.connect(self.expire_post)
        self.douyin_profile = None
        self.douyin_guest = None
        self.more_job = None
        self.pending_verification = None
        self.parser = None
        self.info = None
        self.parsed_url = ""
        self.public_media = None
        self.batch_running = False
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
        from app.link_input import install
        install(self)
        self.input.textChanged.connect(self.invalidate_result)
        self.load_history()
        self.restore_logins()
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
        if self.batch_running:
            return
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
        self.parse_btn.setEnabled(not self.batch_running and not missing)
        return not missing

    def version_line(self, line):
        if line.strip() and len(line.strip()) < 80:
            self.engine_version = redact(line.strip())
            self.version_label.setText(f"软件版本：{VERSION}　｜　解析引擎：{self.engine_version}")

    def save_settings(self):
        try:
            self.config.update(directory=self.directory.text(),
                               auto_clip=self.clip_switch.isChecked(),
                               bili_direct=self.bili_switch.isChecked(),
                               show_logs=self.log_toggle.isChecked(),
                               reduced_motion=self.reduced_switch.isChecked())
            atomic_json(DATA / "settings.json", self.config)
        except OSError as e:
            self.say("设置无法保存：" + explain(str(e)))

    def session_for(self, url):
        if kuaishou_link(url):
            return None  # Public share pages never use account cookies.
        return self.sessions.get(site_for(url))

    def restore_logins(self):
        for site in SITES:
            try:
                data = remember.load(DATA, site)
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                self.saved_sites.add(site)
                self.card_state(site, "已过期或无法恢复，请重新登录")
                continue
            profile = None
            if site == "抖音":
                try:
                    from app.verification import imported_douyin_profile
                    profile = imported_douyin_profile(self, data)
                except (ImportError, OSError, RuntimeError):
                    self.saved_sites.add(site)
                    self.card_state(site, "无法加载登录组件")
                    continue
            self.saved_sites.add(site)
            self.apply_session(site, data, profile, restoring=True)
        self.clear_session.setEnabled(bool(self.saved_sites))
        if self.sessions:
            self.session_label.setText(f"已恢复 {len(self.sessions)} 个网站的登录信息")
            self.say("已恢复登录信息，粘贴链接即可解析。")

    def store_login(self, site, data):
        if data:
            remember.save(DATA, site, data)
            self.saved_sites.add(site)
        elif site in self.saved_sites:
            remember.path(DATA, site).unlink(missing_ok=True)
            self.saved_sites.discard(site)

    def toggle_remember(self, site, enabled):
        try:
            self.store_login(site, self.sessions[site] if enabled else None)
        except (OSError, ValueError):
            self.remember_boxes[site].setChecked(site in self.saved_sites)
            self.message("无法更改记住登录", "请检查本机加密功能和文件权限，之前的选择保持不变。")
            return
        self.card_state(site, "下次启动自动恢复" if enabled else "仅本次运行有效")

    def change_session(self, site=None, clear=False, *, web=False, retry=False):
        if self.batch_running or self.parser or self.active or any(t.state == "等待" for t in self.tasks):
            self.message("任务进行中", "请先完成或取消解析和队列任务，再更改 Cookie。")
            return
        data = None
        keep = False
        if not clear:
            if web and not site:
                default = site_for(self.pending_verification or "") or self.session_site or next(iter(SITES))
                site, ok = QInputDialog.getItem(self, "选择网站", "仅为以下网站使用本次验证状态",
                                                list(SITES), list(SITES).index(default), False)
                if not ok:
                    return
            if web:
                try:
                    from app.verification import verify_site
                    retry_url = self.pending_verification
                    if site_for(retry_url or "") != site:
                        retry_url = None
                    data = verify_site(self, site, retry_url)
                except (ImportError, OSError, RuntimeError):
                    self.message("无法打开验证窗口", "请检查是否已完整解压程序。也可以选择手动导入文件。")
                    return
                if not data:
                    return
                if isinstance(data, tuple):
                    if not self.apply_session(site, *data):
                        return
                else:
                    self.apply_session(site, data)
                if retry_url:
                    self.tabs.setCurrentIndex(0)
                    self.parse(retry_url=retry_url)
                return
            site, name, keep = choose_cookie_file(self, site)
            if not name:
                return
            try:
                data = read_cookies(Path(name), site)
            except CookieError as error:
                self.message("未更改 Cookie", str(error))
                return
            except OSError:
                self.message("未更改 Cookie", "无法读取文件，请检查文件位置和访问权限。")
                return
            except ValueError:
                self.message("未更改 Cookie", "内容不完整或编码有误，请重新导出 UTF-8 的 Netscape 格式文件。")
                return
        if data and site == "抖音":
            from app.verification import imported_douyin_profile
            self.apply_session(site, data, imported_douyin_profile(self, data), keep)
        else:
            retry_url = self.pending_verification if retry and site == "YouTube" and data else None
            if self.apply_session(site, data, keep=keep) and youtube_video(retry_url or ""):
                self.tabs.setCurrentIndex(0)
                self.parse(retry_url=retry_url)

    def apply_session(self, site, data, profile=None, keep=False, *, restoring=False):
        if not restoring:
            if site is None:
                for name in list(self.saved_sites):
                    try:
                        self.store_login(name, None)
                    except OSError:
                        continue
                if self.saved_sites:
                    self.message("部分文件未清除", "下次启动仍可能恢复这些网站，请检查文件权限后再次清除。"
                                 + "、".join(sorted(self.saved_sites)))
            else:
                try:
                    self.store_login(site, data if keep else None)
                except (OSError, ValueError):
                    if profile:
                        profile.deleteLater()
                    self.message("无法更新登录信息", "请检查本机加密功能和文件权限，之前的选择保持不变。")
                    return False
        if site in (None, "抖音"):
            self.stop_more()
            self.recent_post = None
            if self.douyin_guest:
                self.douyin_guest.deleteLater()
                self.douyin_guest = None
            if self.douyin_profile:
                self.douyin_profile.deleteLater()
            self.douyin_profile = profile
        if data:
            self.sessions.pop(site, None)
            self.sessions[site] = data
        elif site:
            self.sessions.pop(site, None)
        else:
            self.sessions.clear()
        self.session_site = next(reversed(self.sessions), None)
        self.session_data = self.sessions.get(self.session_site)
        self.invalidate_result()
        for name in ([site] if site else SITES):
            state = "已恢复 · 待验证" if restoring else "已载入 Cookie · 待解析"
            self.card_state(name, state if data else ("保存文件未删除" if name in self.saved_sites else "未启用"))
        msg = f"已为{site}载入 Cookie" if data else "已清除" + (site or "全部") + " Cookie"
        if not data and site is None and self.saved_sites:
            msg = "本次登录已清除，部分保存文件仍在"
        self.session_label.setText(f"{msg} · 已启用 {len(self.sessions)} 个网站")
        self.clear_session.setEnabled(bool(self.sessions or self.saved_sites))
        from app.link_input import clipboard_sequence
        self.clip_sequence = clipboard_sequence()
        self.say(msg + ("。复制本站视频链接后切回下载页即可解析。" if data and self.clip_switch.isChecked() else "。"))
        self.update_source()
        return True

    def card_state(self, site, text):
        dot, state, clear = self.login_cards[site]
        active = site in self.sessions
        color = "#16a076" if "成功" in text else "#db9223" if active else "#a6b4c8"
        dot.setStyleSheet(f"background:{color};border-radius:5px;")
        state.setText(text)
        clear.setEnabled(active or site in self.saved_sites)
        box = self.remember_boxes[site]
        box.setEnabled(active)
        box.setChecked(site in self.saved_sites)
        self.sign_buttons[site].setText("重新登录" if active else "登录")

    def choose_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "选择下载保存目录", self.directory.text())
        if directory:
            self.directory.setText(directory)
            self.save_settings()

    def application_changed(self, state):
        from app.link_input import clipboard_sequence, copied_video
        if state != Qt.ApplicationState.ApplicationActive:
            return
        seq = clipboard_sequence()
        if not seq or self.clip_sequence == seq:
            return
        self.clip_sequence = seq
        if (self.closing or not self.sessions or not self.clip_switch.isChecked()
                or not self.isVisible() or QApplication.activeModalWidget() or self.batch_running
                or not self.batch.isHidden() or self.updater or self.tabs.currentIndex() not in (0, 3)):
            return
        url = copied_video(QApplication.clipboard().text(), self.sessions)
        if url and (url not in links(self.input.toPlainText()) or not (self.info or self.parser)):
            self.tabs.setCurrentIndex(0)
            self.receive_links(url)

    def update_source(self):
        urls = links(self.input.toPlainText())
        site = site_for(urls[0]) if len(urls) == 1 else None
        if len(urls) == 1 and kuaishou_link(urls[0]):
            self.source.setText("快手 · 公开分享页")
        else:
            self.source.setText("已启用登录信息" if site in self.sessions else "")

    def receive_links(self, text):
        if self.batch_running or self.closing or self.updater:
            return
        urls = links(text)
        if not urls:
            self.say("没有找到视频网址，请复制视频链接。")
            return
        if len(urls) > 1:
            from app.batch import run_batch
            run_batch(self, text)
            return
        if self.parser and not self.batch_running and normalize(urls[0]) == self.parsed_url:
            return
        self.batch.hide()
        self.input.setPlainText(urls[0])
        self.paste_timer.start(80)

    def parse_pasted(self):
        if self.closing or self.batch_running or self.updater or not self.batch.isHidden():
            return
        if self.parser:
            self.paste_timer.start(80)
            return
        if self.recent_post:
            expires, info = self.recent_post
            urls = links(self.input.toPlainText())
            if (len(urls) == 1 and normalize(urls[0]) == info["webpage_url"]
                    and time.monotonic() < expires and self.check_dependencies()):
                self.parsed_url = info["webpage_url"]
                self.public_media = self.parse_json = info
                self.parse_bili = self.parse_direct = False
                self.parse_log = "已复用刚刚核对的作品。点击「解析链接」可重新获取。"
                self.attempt_log = ""
                self.tree.setCurrentItem(None)
                self.parse_done(0, False)
                return
        self.parse()

    def clear_input(self):
        self.input.clear()
        self.invalidate_result()

    def invalidate_result(self, *, editing=True):
        self.stop_more()
        self.pending_verification = None
        self.public_media = None
        self.paste_timer.stop()
        if editing:
            self.update_source()
        if editing and not self.batch_running:
            self.say("粘贴链接即可解析，多个链接可批量排队。" if not self.input.toPlainText() else "按回车或点击「解析链接」。")
        self.open_post.hide()
        self.session_hint.hide()
        self.session_hint.setText("手动导入文件…")
        self.web_hint.hide()
        if self.parser:
            self.cancel_parse()
        if self.cover_reply:
            reply, self.cover_reply = self.cover_reply, None
            reply.abort()
        self.info = None
        self.add_btn.setEnabled(False)
        self.title.setText("解析后显示视频信息")
        self.meta.setText("作者、时长与来源以解析结果为准")
        self.cover.clear()
        self.cover.setText("暂无封面")
        self.quality.clear()
        update_mode(self)
        self.info_box.hide()

    def parse(self, *, retry_url=None):
        if self.parser or self.updater or (self.batch_running and not retry_url) or not self.check_dependencies():
            return
        urls = [retry_url] if retry_url else links(self.input.toPlainText())
        if not urls:
            self.say("链接无效，请粘贴以 http:// 或 https:// 开头的视频链接。")
            return
        url = urls[0]
        if len(urls) > 1:
            from app.batch import run_batch
            run_batch(self, self.input.toPlainText())
            return
        self.invalidate_result(editing=False)
        if not self.batch_running:
            self.batch.hide()
        if douyin_link(normalize(url)):
            self.parse_public_post(normalize(url))
            return
        bili = bili_video_url(url)
        self.parsed_url = bili or normalize(url)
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
            prefix = f"已启用{site_for(self.parsed_url)} Cookie。" if self.session_for(self.parsed_url) else ""
            if kuaishou_link(self.parsed_url):
                self.say(prefix + "正在读取快手分享页并检查画质，可随时取消…")
            else:
                self.say(prefix + "正在解析，最长等待 90 秒，可随时取消…")
        self.parser = Process(self)
        self.parser.cookies = self.session_for(self.parsed_url)
        if self.parser.cookies:
            self.session_label.setText(f"{site_for(self.parsed_url)} · 正在使用 Cookie 解析")
        self.parser.line.connect(self.parse_line)
        self.parser.ended.connect(self.parse_done)
        timeout = 25 if self.parse_direct else max(1, round(self.parse_deadline - time.monotonic()))
        if kuaishou_link(self.parsed_url):
            timeout = 30
        args = engine_args() + site_args(self.parsed_url) + route_args(self.parse_direct)
        self.parser.start(bundled("yt-dlp.exe"), args + ["-S", VIDEO_SORT, "--dump-single-json", "--skip-download", "--", self.parsed_url], timeout)

    def parse_public_post(self, post):
        self.recent_post = None
        self.parsed_url = post
        self.parse_bili = self.parse_direct = False
        self.parse_json = None
        self.parse_log = self.attempt_log = ""
        self.tree.setCurrentItem(None)
        try:
            from app.public_post import PublicPost
            # Keep static player resources in memory across guest requests.
            if not self.douyin_profile and not self.douyin_guest:
                from PySide6.QtWebEngineCore import QWebEngineProfile
                self.douyin_guest = QWebEngineProfile(self)
                self.douyin_guest.downloadRequested.connect(lambda request: request.cancel())
            job = PublicPost(self, post, profile=self.douyin_profile or self.douyin_guest)
        except (ImportError, OSError, RuntimeError):
            self.say("无法加载抖音解析组件，请检查程序是否完整解压。")
            return
        self.parser = job
        self.parse_btn.setEnabled(False)
        self.parse_cancel.setEnabled(True)
        self.title.setText("正在读取抖音作品…")
        self.cover.setText("解析中…")
        self.meta.setText("正在确认画质和音轨")
        self.say("正在后台解析抖音链接，可随时取消。")
        job.progress.connect(self.title.setText)
        job.ended.connect(self.web_finished)
        job.start()

    def web_finished(self, code, cancelled):
        job = self.parser
        if job is not self.sender():
            return
        self.parser = None
        job.deleteLater()
        self.parse_cancel.setEnabled(False)
        self.parse_btn.setEnabled(not self.batch_running and not dependencies())
        if self.closing or cancelled:
            if not self.closing:
                self.say("解析已取消。")
            return
        self.parsed_url = job.post
        if code or not job.info:
            self.say(job.error or "未找到该作品可用的音视频。")
            if self.douyin_profile:
                self.card_state("抖音", "网页解析未通过")
            if not self.batch_running:
                self.pending_verification = job.post
                self.web_hint.setText("重新登录抖音" if self.douyin_profile else "登录抖音")
                self.web_hint.show()
                self.session_hint.show()
                self.open_post.setVisible(douyin_post(job.post))
            return
        self.public_media = self.parse_json = job.info
        if not self.batch_running:
            self.recent_post = (time.monotonic() + 60, job.info)
            self.recent_timer.start(60000)
        self.parse_log = "已从作品网页确认视频和音轨。"
        self.parse_done(0, False)
        if not self.batch_running and self.info and (job.embedded or job.used_full_page):
            from app.public_post import PublicPost
            self.more_job = PublicPost(self, job.post, profile=job.profile)
            self.more_job.more = True
            self.more_job.ended.connect(self.more_finished)
            self.meta.setText(self.meta.text() + "　 · 　正在检查更多画质…")
            self.more_job.start()

    def stop_more(self):
        job, self.more_job = self.more_job, None
        if job:
            job.cancel()

    def more_finished(self, code, cancelled):
        job = self.sender()
        job.deleteLater()
        if job is not self.more_job:
            return
        self.more_job = None
        self.meta.setText(self.meta.text().removesuffix("　 · 　正在检查更多画质…"))
        media = self.public_media
        if (code or cancelled or not job.info or not media or media["webpage_url"] != job.post
                or abs(job.info["duration"] - media["duration"]) > 1):
            return
        formats = {f["format_id"]: f for f in media["formats"]}
        for fmt in job.info["formats"]:
            formats.setdefault(fmt["format_id"], fmt)
        if len(formats) == len(media["formats"]):
            return
        media["formats"] = sorted(formats.values(), key=lambda f: min(f["width"], f["height"]), reverse=True)
        self.info = summarize(media)
        selected = self.quality.currentData()
        choices = quality_options(self.info)
        self.quality.set_options(choices)
        if selected in choices:
            self.quality.group.button(choices.index(selected) + 1).setChecked(True)
        update_mode(self)

    def expire_post(self):
        if self.recent_post and time.monotonic() >= self.recent_post[0]:
            self.recent_post = None

    def open_post_page(self):
        if douyin_post(self.parsed_url) or kuaishou_link(self.parsed_url) or youtube_video(self.parsed_url):
            QDesktopServices.openUrl(QUrl(self.parsed_url))

    def safe_output(self, line, url):
        # The Douyin extractor overwrites detail failures with a generic cookie hint.
        # Retain only a fixed diagnostic, never the request or its credentials.
        if douyin_post(url) and "[Douyin]" in line and "web detail JSON" in line:
            for code in ("403", "404", "429"):
                if f"HTTP Error {code}" in line:
                    return f"抖音详情 HTTP {code}"
            if "timed out" in line.lower() or "timeout" in line.lower():
                return "抖音详情请求超时"
            if "failed to download" in line.lower() or "failed to parse" in line.lower():
                return "抖音详情无有效响应"
        if not self.session_for(url):
            return redact(line)
        # Never expose engine output containing cookie values in the log.
        if line.startswith("ERROR:") and needs_session(line):
            return "ERROR: Sign in required"
        if line.startswith("ERROR:") or "超时" in line:
            return "ERROR: VD " + explain(line)
        return "[已隐藏含登录信息的引擎输出]"

    def failure_reason(self, log, url):
        error = last_error(log)
        if douyin_post(url) and needs_session(log):
            for marker, reason in (
                    ("抖音详情 HTTP 403", "抖音拒绝了视频详情请求（HTTP 403）。网页能播放也可能发生，请稍后重试。"),
                    ("抖音详情 HTTP 404", "未找到抖音作品（HTTP 404），请检查作品是否已删除或链接失效。"),
                    ("抖音详情 HTTP 429", "抖音限制了请求频率（HTTP 429），请稍后再试。"),
                    ("抖音详情请求超时", "抖音视频详情请求超时，请检查网络后重试。"),
                    ("抖音详情无有效响应", "抖音未返回有效的视频详情，请在原网页检查作品。")):
                if marker in log:
                    return reason
            if self.session_for(url):
                return "引擎仍要求验证，未取得抖音视频详情。请检查作品能否播放，暂时无法判断登录状态。"
        if self.session_for(url) and error.startswith("VD "):
            return error[3:].splitlines()[0]
        return explain(log)

    def parse_line(self, line):
        if line.startswith("{"):
            try:
                self.parse_json = json.loads(line)
                return
            except ValueError:
                pass
        safe = self.safe_output(line, self.parsed_url) + "\n"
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
        self.parse_btn.setEnabled(not self.batch_running and not dependencies())
        self.parse_cancel.setEnabled(False)
        if self.closing:
            return
        used_session = not self.public_media and bool(self.session_for(self.parsed_url))
        if used_session:
            state = "已取消" if cancelled else "解析未通过"
            self.card_state(site_for(self.parsed_url), state)
            self.session_label.setText(f"{site_for(self.parsed_url)} · 已传入 Cookie · {state}")
        if cancelled:
            self.say("解析已取消。")
        elif code != 0 or not self.parse_json:
            reason = self.failure_reason(self.attempt_log, self.parsed_url)
            if self.parse_bili and "412" in reason:
                reason = "B 站拒绝了当前请求（HTTP 412）。" + (
                    "请检查网络或稍后再试。" if self.bili_switch.isChecked()
                    else "可在设置中开启“B 站优先直连”后重试。")
            site = site_for(self.parsed_url)
            if douyin_post(self.parsed_url) or (kuaishou_link(self.parsed_url) and not self.batch_running):
                self.open_post.show()
            detail = douyin_post(self.parsed_url) and "抖音详情" in self.attempt_log
            if site == "YouTube" and needs_session(self.attempt_log):
                reason = ("YouTube 仍要求验证。请确认账号能播放，并检查导入文件是否已过期。" if used_session else
                          "YouTube 要求登录验证。请点「登录 YouTube」，回到 YouTube 后确认使用，拾光会重试这条链接。")
                if not self.batch_running and youtube_video(self.parsed_url):
                    self.pending_verification = self.parsed_url
                    self.open_post.show()
                    self.web_hint.setText("登录 YouTube")
                    self.web_hint.show()
                    self.session_hint.setText("导入文件并重试…")
                    self.session_hint.show()
            elif site and not kuaishou_link(self.parsed_url) and needs_session(self.attempt_log):
                if not detail or ("抖音详情 HTTP 403" in self.attempt_log and not used_session):
                    self.pending_verification = self.parsed_url
                    self.web_hint.setText(f"打开{site}验证")
                    self.web_hint.show()
                    self.session_hint.show()
                if not detail and not used_session:
                    reason = "请打开网站完成登录或访客验证，确认后将自动重新解析。"
                elif not detail and not douyin_post(self.parsed_url):
                    reason = "网站仍要求验证。请检查账号权限或重新验证。"
            elif site == "YouTube" and "no video formats" in self.attempt_log.lower():
                reason = "YouTube 没有返回可用画质。请确认视频可以播放，并检查解析引擎更新。"
            elif site and not kuaishou_link(self.parsed_url) and not used_session and "no video formats" in self.attempt_log.lower():
                reason += " 如网页明确要求登录，可在设置中打开网站验证。"
            if used_session and "Cookie 文件" not in reason:
                reason = f"本次已传入{site} Cookie。" + reason
            elif site and not kuaishou_link(self.parsed_url) and needs_session(self.attempt_log):
                reason = f"本次未使用{site} Cookie。" + reason
            if detail and "抖音详情 HTTP 403" in self.attempt_log:
                prefix = "本次已传入抖音 Cookie。" if used_session else "本次未使用抖音 Cookie。"
                reason = prefix + "抖音详情请求被拒绝（HTTP 403）。请稍后重试。"
            self.say("解析失败：" + reason)
        else:
            try:
                self.info = summarize(self.parse_json)
            except ValueError as e:
                self.say(str(e))
                self.show_logs()
                return
            if used_session:
                self.card_state(site_for(self.parsed_url), "解析成功 · 本次运行")
                self.session_label.setText(f"{site_for(self.parsed_url)} · 已传入 Cookie · 解析成功")
            self.title.setText(self.info.get("title") or "未命名视频")
            duration = self.info.get("duration")
            duration_text = f"{int(duration)//60}:{int(duration)%60:02d}" if duration is not None else "未知"
            self.meta.setText(f"作者：{self.info.get('uploader') or self.info.get('creator') or '未知'}　｜　时长：{duration_text}　｜　来源：{self.info.get('extractor') or '未知'}")
            if self.public_media:
                self.meta.setText(f"{duration_text}　 · 　MP4　 · 　抖音")
            self.quality.set_options(quality_options(self.info))
            update_mode(self)
            if not self.batch_running:
                self.info_box.show()
                self.result_reveal.play()
            self.add_btn.setEnabled(not self.batch_running)
            if self.public_media and self.douyin_profile:
                self.card_state("抖音", "解析成功 · 本次运行")
                self.session_label.setText("抖音 · 解析成功")
            self.say("解析成功。请选择视频或音频，再加入队列。")
            if not self.batch_running:
                self.fetch_cover(self.info.get("thumbnail"))
        self.parse_json = None
        self.show_logs()

    def cancel_parse(self):
        if self.parser:
            self.parser.cancel()

    def fetch_cover(self, url):
        self.cover.clear()
        self.cover.setText("暂无封面")
        if self.public_media and not url:
            self.cover.setText("▶  MP4")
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
        media = self.public_media
        if media and quality:
            # Each queued item needs its own URL and expected byte count, independent of later selections.
            selected = [f for f in media["formats"] if (f["width"], f["height"]) == (quality.width, quality.height)]
            if not selected:
                self.say("所选画质已不可用，请重新解析。")
                return
            media = dict(media, formats=selected[:1])
        task = Task(self.info.get("title") or "未命名视频", self.parsed_url, mode, quality, directory, key,
                    direct=self.parse_direct, required_space=required, public_media=media,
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
        args = engine_args() + site_args(task.url) + route_args(task.direct) + ["--newline", "--progress", "--continue", "--no-overwrites", "--no-simulate",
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
        if task.public_media:
            # Keep temporary player links out of process arguments, history and files.
            runner = self.runner
            runner.start(bundled("yt-dlp.exe"), args + ["--no-cache-dir", "--load-info-json", "-"])
            runner.p.write(json.dumps(task.public_media).encode("ascii"))
            runner.p.closeWriteChannel()
        else:
            self.runner.cookies = self.session_for(task.url)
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
            if not line.startswith("VDPOST:") and not self.session_for(task.url):
                self.append_log(task, line)
        else:
            if task.public_media:
                if line.startswith("ERROR:"):
                    self.append_log(task, "网页视频下载失败，临时地址可能已失效。")
                return
            line = self.safe_output(line, task.url)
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
            if task.public_media:
                self.fail_task("网页视频下载失败。地址可能已失效，请重新解析作品后再加入队列。")
                return
            reason = self.failure_reason(task.attempt_log, task.url)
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
            if site_for(task.url) == "YouTube" and needs_session(task.attempt_log):
                reason = "YouTube 要求验证。请在「登录状态」登录 YouTube 后重新解析。"
            elif site_for(task.url) and needs_session(task.attempt_log) and "抖音详情" not in task.attempt_log:
                reason += " 可在设置与说明中打开网站验证后重新解析。"
            self.fail_task(reason)
            return
        path = Path(task.final)
        try:
            path = path.resolve()
            if not task.final or path.parent != Path(task.stage).resolve() or not path.is_file() or path.stat().st_size == 0:
                raise ValueError("没有生成可校验的最终文件，未标记完成。")
            if task.public_media and task.mode == "video":
                expected = task.public_media["formats"][0].get("filesize")
                if expected and path.stat().st_size != expected:
                    raise ValueError("网页视频文件大小与来源不符，请重新解析。")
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
        if state == "完成":
            task.public_media = None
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
        if self.batch_running or self.active or self.parser or self.updater or any(t.state == "等待" for t in self.tasks):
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
        if self.batch_running or self.active or self.parser or any(t.state == "等待" for t in self.tasks):
            if not self.message("退出软件", "退出会取消解析和未完成任务，并结束相关子进程。临时文件将保留；下次打开不自动恢复队列。是否退出？", True):
                event.ignore()
                return
        self.closing = True
        self.stop_more()
        self.paste_timer.stop()
        self.reconnect_timer.stop()
        for process in (self.runner, self.parser, self.version_process):
            if process and not process.done:
                process.shutdown()
        if self.cover_reply:
            self.cover_reply.abort()
        self.sessions.clear()
        self.recent_timer.stop()
        self.recent_post = None
        if self.douyin_guest:
            self.douyin_guest.deleteLater()
            self.douyin_guest = None
        if self.douyin_profile:
            self.douyin_profile.deleteLater()
            self.douyin_profile = None
        self.session_data = self.session_site = None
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
