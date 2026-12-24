"""Read only the single visible HTML5 player on a public Douyin work page."""
import json
import re
import time

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QWidget, QVBoxLayout

from app.core import bundled
from app.process import Process
from app.sites import douyin_link, douyin_post, normalize
from app.verification import SitePage


def embed_url(post):
    return "https://open.douyin.com/player/video?vid=" + post.rsplit("/", 1)[1]


_PLAYER_START = r"""
(() => {
    const embed = location.origin === 'https://open.douyin.com' && location.pathname === '/player/video';
    const selector = embed ? 'video' : '[data-e2e="player-container"] video';
    const players = [...document.querySelectorAll(selector)].filter(v => {
        const player = embed ? v : v.closest('[data-e2e="player-container"]');
        const r = player.getBoundingClientRect();
        return player.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
            Math.min(innerWidth,r.right)-Math.max(0,r.left)>180 &&
            Math.min(innerHeight,r.bottom)-Math.max(0,r.top)>120;
    });
    if (players.length !== 1) return '';
    const v = players[0];
    if (v.mediaKeys || v.controlsList.contains('nodownload')) return 'restricted';
"""

PLAYER = _PLAYER_START + r"""
    let title = document.title;
    if (embed) {
        const [author, caption] = document.body.innerText.trim().split(/\r?\n/, 2);
        title = author.startsWith('@') && caption ? caption : '';
    }
    return JSON.stringify([embed ? location.href : location.origin+location.pathname, title,
        [v.currentSrc, v.src, ...Array.from(v.querySelectorAll('source'), s=>s.src)]]);
})()
"""


# Read only unlocked, numbered choices on the same visible work. The isolated
# script world belongs to this temporary page and is destroyed on navigation.
MORE_PLAYER = _PLAYER_START + r"""
    if (embed || location.origin + location.pathname !== EXPECTED_POST) return '';
    const root = v.closest('[data-e2e="player-container"]');
    const items = [...root.querySelectorAll('.xgplayer-playclarity-setting .item')];
    const allowed = items.filter(e => !e.children.length && !e.matches('[disabled],[aria-disabled=true],.disabled')
        && /^(?:流畅|标清|高清|超清|蓝光|原画)?\s*(?:\d{3,4}P|[248]K)$/i.test(e.textContent.trim()));
    if (!allowed.length) return '';
    const src = v.currentSrc || v.src;
    if (!src.startsWith('https://')) return '';
    v.pause();
    const scan = globalThis.videoDeskScan ??= {todo: allowed.map(e=>e.textContent), urls: []};
    if (scan.pending) {
        if (performance.now() - scan.when < 450) return '';
        if (allowed.some(e => e.textContent === scan.pending && e.classList.contains('selected'))
            && src !== scan.previous) {
            scan.urls.push(src);
        } else if (performance.now() - scan.when < 2500) {
            return '';
        }
        scan.pending = null;
    }
    while (scan.todo.length) {
        const label = scan.todo.shift();
        const item = allowed.find(e => e.textContent === label);
        if (!item) continue;
        if (item.classList.contains('selected')) {
            scan.urls.push(src);
            continue;
        }
        scan.previous = src;
        scan.when = performance.now();
        scan.pending = item.textContent;
        item.click();
        return '';
    }
    return JSON.stringify([location.origin+location.pathname, document.title, scan.urls]);
})()
"""


def player_sources(raw, post, *, embedded=False):
    if not raw or not douyin_post(post):
        return None
    try:
        page, title, sources = json.loads(raw)
    except (ValueError, TypeError):
        return None
    expected = embed_url(post) if embedded else post
    if page != expected or not isinstance(title, str) or not isinstance(sources, list):
        return None
    urls = [s for s in sources if isinstance(s, str) and len(s) < 8192 and re.fullmatch(
        r'https://[a-zA-Z0-9-]+\.(?:zjcdn\.com|douyinvod\.com)/[^\s"\\#\x00-\x1f]+', s)]
    if urls:
        title = title.removesuffix(" - 抖音").strip()
        if not title or "douyin.com" in title or title == "抖音":
            title = "抖音作品 " + post.rsplit("/", 1)[1]
        return title[:160], list(dict.fromkeys(urls))[:12]


def public_info(post, title, url, data, size):
    streams = data["streams"]
    video = next(s for s in streams if s["codec_type"] == "video" and s.get("width") and s.get("height"))
    audio = next(s for s in streams if s["codec_type"] == "audio")
    fmt = dict(url=url, ext="mp4", format_id=f"public-{video['width']}x{video['height']}", width=video["width"], height=video["height"],
               vcodec=video["codec_name"], acodec=audio["codec_name"], filesize=size)
    return dict(id=post.rsplit("/", 1)[1], title=title, webpage_url=post, extractor="抖音网页",
                duration=float(data["format"]["duration"]), formats=[fmt])


class PublicPost(QWidget):
    ended = Signal(int, bool)
    progress = Signal(str)

    def __init__(self, parent, post, *, profile=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        if not douyin_link(post):
            raise ValueError("需要抖音单个作品链接")
        self.post = post
        self.info = self.reply = self.probe = None
        self.error = ""
        self.last_second = 0
        self.embed_loaded = None
        self.polling = False
        self.more = False
        self.used_full_page = False
        self.embedded = False
        self.done = False
        # Chromium needs a viewport for layout. Never show or focus a second window.
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.resize(960, 680)
        box = QVBoxLayout(self)
        self.view = QWebEngineView(self)
        self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        box.addWidget(self.view, 1)
        self.profile = profile or QWebEngineProfile(self)
        if not self.profile.isOffTheRecord():
            raise RuntimeError("Temporary profile unavailable")
        if not profile:
            self.profile.downloadRequested.connect(lambda request: request.cancel())
        self.page = SitePage(self.profile, self.view)
        self.page.site = "抖音"
        self.page.setAudioMuted(True)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadImages, False)
        self.view.setPage(self.page)
        # Reuse the TLS connection pool only inside this isolated browser profile.
        if not hasattr(self.profile, "media_network"):
            self.profile.media_network = QNetworkAccessManager(self.profile)
        self.network = self.profile.media_network
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.page.urlChanged.connect(self.resolve_short)
        self.page.loadFinished.connect(self.loaded)

    def start(self):
        self.show()
        self.started = time.monotonic()
        self.timer.start(250 if self.more else 100)
        if self.more:
            self.view.setUrl(QUrl(self.post))
        elif douyin_post(self.post):
            self.open_target()
        else:
            self.view.setUrl(QUrl(self.post))

    def resolve_short(self, url):
        if self.done or douyin_post(self.post):
            return
        target = normalize(url.toString())
        if douyin_post(target):
            self.post = target
            QTimer.singleShot(0, self, self.open_target)

    def open_target(self):
        if self.done:
            return
        self.embedded = True
        self.view.setUrl(QUrl(embed_url(self.post)))
        QTimer.singleShot(12000, self, self.check_embed)

    def loaded(self, ok):
        if self.embedded and ok and self.page.url().toString() == embed_url(self.post):
            self.embed_loaded = time.monotonic()

    def check_embed(self):
        if self.done or not self.embedded or self.reply or self.probe:
            return
        # Give a late-loading player time to attach its video before switching pages.
        if self.embed_loaded is None or time.monotonic() - self.embed_loaded < 5:
            QTimer.singleShot(5000, self, self.full_page)
        else:
            self.full_page()

    def full_page(self):
        if self.done or not self.embedded or self.reply or self.probe:
            return
        self.embedded = False
        self.used_full_page = True
        self.progress.emit("正在加载抖音作品页…")
        self.view.setUrl(QUrl(self.post))

    def tick(self):
        elapsed = int(time.monotonic() - self.started)
        if self.info and (elapsed >= 60 or time.monotonic() >= self.extra_deadline):
            self.accept()
            return
        if elapsed >= 60:
            self.error = "抖音作品加载超过 60 秒，请检查链接或登录状态后重试。"
            self.reject()
            return
        if elapsed != self.last_second:
            self.last_second = elapsed
            stage = "正在确认画质和音轨" if self.reply or self.probe else "正在读取抖音作品"
            self.progress.emit(f"{stage} · {elapsed} 秒")
        if self.probe or self.reply or not douyin_post(self.post):
            return
        if self.embedded and self.page.url().host() != "open.douyin.com":
            return
        if not self.polling:
            self.polling = True
            script = MORE_PLAYER.replace("EXPECTED_POST", json.dumps(self.post)) if self.more else PLAYER
            self.page.runJavaScript(script, 1, self.received)

    def received(self, raw):
        self.polling = False
        if self.done or self.reply or self.probe:
            return
        result = player_sources(raw, self.post, embedded=self.embedded)
        current = self.page.url().toString()
        matches = current == embed_url(self.post) if self.embedded else current.split("?")[0] == self.post
        if matches and raw == "restricted":
            self.error = "播放器限制下载，已停止解析。"
            self.reject()
            return
        if result and matches:
            self.title, self.urls = result
            self.view.stop()
            # Release the hidden player before probing, avoiding two concurrent transfers.
            self.page.runJavaScript("""
                for (const v of document.querySelectorAll('video')) {
                    v.pause();
                    v.preload = 'none';
                    v.removeAttribute('src');
                    v.querySelectorAll('source').forEach(s => s.remove());
                    v.load();
                }
            """, 1)
            self.read_header()

    def read_header(self):
        if not self.urls:
            if self.info:
                self.accept()
                return
            if self.embedded:
                self.full_page()
                return
            self.error = "未能确认公开 MP4 的画面和声音，请检查原网页或稍后再试。"
            self.reject()
            return
        self.progress.emit("正在确认画质和音轨…")
        self.media = self.urls.pop(0)
        request = QNetworkRequest(QUrl.fromEncoded(self.media.encode()))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setRawHeader(b"Range", b"bytes=0-2097151")
        for attr in (QNetworkRequest.Attribute.CookieLoadControlAttribute,
                     QNetworkRequest.Attribute.CookieSaveControlAttribute):
            request.setAttribute(attr, QNetworkRequest.LoadControl.Manual.value)
        request.setTransferTimeout(6000 if self.info else 15000)
        self.reply = self.network.get(request)
        self.reply.setReadBufferSize(2097153)
        self.reply.readyRead.connect(self.bound_header)
        self.reply.finished.connect(self.header_ready)

    def bound_header(self):
        reply = self.reply
        if not reply:
            return
        if reply.bytesAvailable() > 2097152:
            reply.abort()
            return
        # Stop once a complete front-loaded MP4 metadata box is available.
        if reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) != 206:
            return
        head = bytes(reply.peek(4096))
        offset = 0
        while offset + 8 <= len(head):
            size = int.from_bytes(head[offset:offset+4], "big")
            if size < 8:
                break
            if head[offset+4:offset+8] == b"moov" and reply.bytesAvailable() >= offset + size:
                reply.finished.disconnect(self.header_ready)
                self.header_ready()
                if reply.isRunning():
                    reply.abort()
                return
            offset += size

    def header_ready(self):
        reply, self.reply = self.reply, None
        reply.deleteLater()
        if self.done:
            return
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status in (401, 403, 429) and self.info:
            self.accept()
            return
        if status in (401, 403, 429):
            self.error = f"网页视频请求被拒绝（HTTP {status}），请稍后再试。"
            self.reject()
            return
        if status not in (200, 206) or reply.error() != reply.NetworkError.NoError:
            self.read_header()
            return
        header = bytes(reply.readAll())
        if b"pssh" in header:
            self.error = "视频含保护信息，已停止解析。"
            self.reject()
            return
        if header[4:8] != b"ftyp" or b"moov" not in header:
            self.read_header()
            return
        total = bytes(reply.rawHeader("Content-Range")).split(b"/")[-1]
        self.size = int(total) if total.isdigit() and len(total) < 18 else None
        self.lines = []
        self.probe = Process(self)
        self.probe.line.connect(self.lines.append)
        self.probe.ended.connect(self.probed)
        self.probe.start(bundled("ffprobe.exe"), ["-v", "quiet", "-protocol_whitelist", "pipe",
            "-f", "mov", "-show_entries", "stream=codec_type,codec_name,width,height:format=duration",
            "-of", "json", "-i", "pipe:0"], 8)
        self.probe.p.write(header)
        self.probe.p.closeWriteChannel()

    def probed(self, code, cancelled):
        self.probe.deleteLater()
        self.probe = None
        if self.done:
            return
        if not code and not cancelled:
            try:
                candidate = public_info(self.post, self.title, self.media, json.loads("".join(self.lines)), self.size)
                if self.info is None:
                    self.info = candidate
                    self.extra_deadline = time.monotonic() + 10
                elif abs(candidate["duration"] - self.info["duration"]) <= 1:
                    fmt = candidate["formats"][0]
                    formats = self.info["formats"]
                    if all(f["format_id"] != fmt["format_id"] for f in formats):
                        formats.append(fmt)
                        formats.sort(key=lambda f: min(f["width"], f["height"]), reverse=True)
            except (ValueError, StopIteration, KeyError, TypeError):
                pass
        self.read_header()

    def accept(self):
        self.finish(0, False)

    def reject(self):
        self.finish(1, not self.error)

    def cancel(self):
        self.finish(1, True)

    def shutdown(self):
        self.cancel()

    def finish(self, code, cancelled):
        if self.done:
            return
        self.done = True
        self.timer.stop()
        self.view.stop()
        if self.reply:
            self.reply.abort()
        if self.probe:
            self.probe.shutdown()
        self.hide()
        self.ended.emit(code, cancelled)
