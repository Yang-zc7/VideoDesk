"""A fresh, off-the-record site window. No connection to an installed browser."""
from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

from app.sites import SITES, douyin_post, filter_cookies, matches, site_for, kuaishou_post


def home(site):
    host = SITES[site][0]
    return "https://" + ("" if site == "Vimeo" else "www.") + host + "/"


def youtube_auth(url):
    return url.scheme() == "https" and url.authority() in (
        "accounts.google.com", "accounts.youtube.com", "consent.youtube.com")


class SitePage(QWebEnginePage):
    blocked = Signal()

    def acceptNavigationRequest(self, url, kind, main_frame):
        if main_frame and self.site == "YouTube" and youtube_auth(url):
            return True
        if main_frame and site_for(url.toString()) != self.site:
            self.blocked.emit()
            return False
        return url.scheme() == "https"

    def javaScriptConsoleMessage(self, *args):
        # Site scripts can log private data. Do not forward it.
        pass


class VerificationDialog(QDialog):
    def __init__(self, parent, site, video_url=None):
        super().__init__(parent)
        self.site = site
        self.data = None
        self.rows = {}
        self.closing = False
        self.loaded = False
        self.setWindowTitle(f"{site} · 网站验证")
        area = self.screen().availableGeometry()
        self.resize(min(980, area.width() - 40), min(740, area.height() - 60))
        self.setStyleSheet("QDialog {background:white;}")
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 14)
        box.setSpacing(10)
        heading = QHBoxLayout()
        self.origin = QLabel(f"{site}  ·  {home(site)}")
        self.origin.setTextFormat(Qt.TextFormat.PlainText)
        self.origin.setObjectName("title")
        heading.addWidget(self.origin, 1)
        heading.addWidget(QLabel("独立窗口 · 仅限本站"))
        box.addLayout(heading)
        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        box.addWidget(self.view, 1)
        # Parenting the view first ensures the page is destroyed before the profile.
        self.profile = QWebEngineProfile(self)
        if not self.profile.isOffTheRecord():
            raise RuntimeError("Temporary profile unavailable")
        self.profile.downloadRequested.connect(lambda request: request.cancel())
        self.page = SitePage(self.profile, self.view)
        self.page.site = site
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        self.view.setPage(self.page)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("muted")
        box.addWidget(self.note)
        info = QLabel(f"确认后会替换{site}的旧登录。勾选「记住登录」可在本机加密保存本站 Cookie，否则仅本次有效。")
        info.setWordWrap(True)
        box.addWidget(info)
        buttons = QHBoxLayout()
        box.addLayout(buttons)
        self.reload_button = QPushButton("重新打开登录页" if site == "YouTube" else "返回网站首页")
        self.reload_button.clicked.connect(self.open_home)
        buttons.addWidget(self.reload_button)
        buttons.addStretch()
        self.remember = QCheckBox("记住登录")
        self.remember.setToolTip("用 Windows 当前用户加密保存本站 Cookie，下次启动自动恢复。请勿在共用账号下勾选。")
        buttons.addWidget(self.remember)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.confirm = QPushButton("确认使用")
        self.confirm.setObjectName("primary")
        self.confirm.setEnabled(False)
        self.confirm.clicked.connect(self.collect)
        buttons.addWidget(self.confirm)
        for button in (self.reload_button, cancel, self.confirm):
            button.setAutoDefault(False)
        # loadAllCookies does not reliably replay cookies already delivered by Qt.
        # Keep Qt objects local to this private window. Serialize only on consent.
        self.store = self.profile.cookieStore()
        self.store.cookieAdded.connect(self.receive)
        self.store.cookieRemoved.connect(self.remove_cookie)
        self.generation = 0
        self.probe = QTimer(self)
        self.probe.setInterval(600)
        self.probe.timeout.connect(self.check_document)
        self.page.loadStarted.connect(self.loading)
        self.page.loadProgress.connect(self.progress)
        self.page.loadFinished.connect(self.finished_loading)
        self.page.urlChanged.connect(self.show_origin)
        self.page.blocked.connect(self.blocked)
        if (site == "抖音" and douyin_post(video_url)) or (site == "快手" and kuaishou_post(video_url)):
            self.loading()
            self.view.setUrl(QUrl(video_url))
        else:
            self.open_home()

    def open_home(self):
        self.loading()
        self.view.setUrl(QUrl("https://www.youtube.com/signin?next=%2F" if self.site == "YouTube" else home(self.site)))

    def can_confirm(self, url):
        if self.site == "YouTube":
            return (url.scheme() == "https" and url.authority() == "www.youtube.com"
                    and url.path() not in ("/signin", "/signin/"))
        return site_for(url.toString()) == self.site

    def show_origin(self, url):
        self.origin.setText(f"{self.site}  ·  https://{url.host()}" if url.scheme() == "https" else self.site)
        if self.site == "YouTube" and not self.can_confirm(url):
            self.loaded = False
            self.confirm.setEnabled(False)
            if youtube_auth(url):
                self.note.setText("请在 Google 页面完成登录。回到 YouTube 并看到自己的头像后，再点「确认使用」。")

    def loading(self):
        self.generation += 1
        self.probe.start()
        self.loaded = False
        self.confirm.setEnabled(False)
        self.note.setText("正在打开网站，请稍候…")

    def check_document(self):
        # A video page can be interactive while background resources still load.
        # Inspect only document readiness and origin in an isolated script world.
        url = self.page.url()
        if self.closing or self.loaded or not self.can_confirm(url):
            return
        generation = self.generation
        self.page.runJavaScript(
            "document.readyState !== 'loading' && document.body ? location.origin : ''",
            1, lambda origin: self.document_ready(generation, origin))

    def document_ready(self, generation, origin):
        if self.closing or generation != self.generation or self.loaded or not origin:
            return
        url = self.page.url()
        if not self.can_confirm(url) or origin != "https://" + url.host():
            return
        self.probe.stop()
        self.loaded = True
        self.confirm.setEnabled(True)
        self.note.setText("请确认右上角已显示自己的 YouTube 头像，再点「确认使用」。" if self.site == "YouTube"
                          else "页面已可操作。完成登录或访客验证后可直接确认，无需等待其他资源。")

    def progress(self, value):
        if self.site == "YouTube" and youtube_auth(self.page.url()):
            return
        if not self.loaded and 0 < value < 100:
            self.note.setText(f"网站加载中 · {value}%　页面打开后再确认。如长时间无响应，可返回首页重试。")

    def blocked(self):
        self.note.setText("已阻止跳转到其他网站。若无法完成登录，请取消并使用手动导入。")

    def finished_loading(self, ok):
        self.generation += 1
        self.probe.stop()
        if self.closing:
            return
        if ok and self.site == "YouTube" and youtube_auth(self.page.url()):
            self.show_origin(self.page.url())
            return
        self.loaded = bool(ok and self.can_confirm(self.page.url()))
        self.confirm.setEnabled(self.loaded)
        if self.loaded:
            self.note.setText("请确认右上角已显示自己的 YouTube 头像，再点「确认使用」。" if self.site == "YouTube"
                              else "在上方网页完成登录或访客验证，再点「确认使用」。请先核对网页域名。")
        else:
            self.note.setText("页面未能打开或需要跨站验证。可以重试，或取消后手动导入已有文件。")

    def receive(self, cookie):
        domain = cookie.domain().lower()
        if self.site == "YouTube" and domain.removeprefix(".") not in ("youtube.com", "www.youtube.com"):
            return
        if not self.closing and matches(domain.removeprefix("."), SITES[self.site]):
            self.rows[(domain, cookie.path() or "/", bytes(cookie.name()))] = cookie

    def remove_cookie(self, cookie):
        self.rows.pop((cookie.domain().lower(), cookie.path() or "/", bytes(cookie.name())), None)

    def collect(self):
        if not self.loaded or not self.can_confirm(self.page.url()):
            return
        lines = [b"# Netscape HTTP Cookie File"]
        for (domain, scope, name), cookie in self.rows.items():
            expiry = 0 if cookie.isSessionCookie() else cookie.expirationDate().toSecsSinceEpoch()
            fields = [(b"#HttpOnly_" if cookie.isHttpOnly() else b"") + domain.encode(), b"TRUE" if domain.startswith(".") else b"FALSE",
                      scope.encode(), b"TRUE", str(expiry).encode(), name, bytes(cookie.value())]
            if not any(b"\t" in f or b"\n" in f or b"\r" in f for f in fields):
                lines.append(b"\t".join(fields))
        raw = b"\n".join(lines)
        try:
            self.data = filter_cookies(raw, self.site)
        except ValueError:
            self.note.setText("未取得可用的本站 Cookie。请完成验证后重试，或取消后手动导入。")
            self.confirm.setEnabled(True)
            return
        self.accept()

    def done(self, result):
        self.closing = True
        self.probe.stop()
        self.view.stop()
        self.rows.clear()
        super().done(result)


def imported_douyin_profile(parent, filtered):
    """Populate a fresh private browser only from the selected site's filtered file."""
    from PySide6.QtCore import QDateTime
    from PySide6.QtNetwork import QNetworkCookie
    profile = QWebEngineProfile(parent)
    profile.downloadRequested.connect(lambda request: request.cancel())
    store = profile.cookieStore()
    for line in filtered.decode("utf-8").splitlines()[1:]:
        host, sub, path, secure, expires, name, value = line.removeprefix("#HttpOnly_").split("\t")
        if not matches(host.lstrip("."), SITES["抖音"]):
            continue
        cookie = QNetworkCookie(name.encode(), value.encode())
        cookie.setPath(path)
        cookie.setSecure(True)
        cookie.setHttpOnly(line.startswith("#HttpOnly_"))
        if sub == "TRUE":
            cookie.setDomain(host)
        if int(expires):
            cookie.setExpirationDate(QDateTime.fromSecsSinceEpoch(int(expires)))
        store.setCookie(cookie, QUrl("https://" + host.lstrip(".") + "/"))
    return profile


def verify_site(parent, site, video_url=None):
    dialog = VerificationDialog(parent, site, video_url)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.data:
            return None
        if site == "抖音" and dialog.data:
            dialog.profile.setParent(parent)
            return dialog.data, dialog.profile, dialog.remember.isChecked()
        return dialog.data, None, dialog.remember.isChecked()
    finally:
        dialog.data = None
        dialog.deleteLater()
