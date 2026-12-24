"""Selected white direction: one centred workflow, with the existing real engine."""
import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QRectF, QSize, QTimer, QThreadPool, Signal
from PySide6.QtGui import QPixmap, QIcon, QColor, QLinearGradient, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QCheckBox, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QAbstractButton,
    QPlainTextEdit, QLineEdit, QComboBox, QTreeWidget, QHeaderView, QAbstractItemView,
    QScrollArea, QFrame, QToolButton, QSizePolicy, QButtonGroup, QGridLayout, QGraphicsDropShadowEffect)

from app.core import ROOT, DATA, VERSION, display_bytes, estimate_sizes
from app.motion import (MotionTabs, Toggle, Toast, PressButton, ModeStrip,
                        MotionPolicy, Reveal, StatusPainter)



# Reuse the prototype's line art with both normal and selected states.
ICONS = {
    "home": "M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
    "time": "M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l3 2",
    "settings": "M9 4l1-2h4l1 2 2 1 2-.2 2 3.5-1.5 2v3.4l1.5 2-2 3.5-2-.2-2 1-1 2h-4l-1-2-2-1-2 .2-2-3.5 1.5-2v-3.4l-1.5-2 2-3.5L7 5z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
    "paste": "M8 5H6q-2 0-2 2v13q0 1 2 1h12q2 0 2-2V7q0-2-2-2h-2M8 3h8v4H8zM8 12h8m-8 4h5",
    "link": "M10 14l4-4M9 8l2-2 1.8-1.8a5 5 0 0 1 7 7L16 15m-1 1-4 4a5 5 0 0 1-7-7l4-4",
    "folder": "M3 9V6q0-2 2-2h5l2 3h7q2 0 2 2v1M3 11h19l-2 8q0 1-2 1H4q-2 0-2-2V7",
    "clip": "M3 4h18v16H3zM10 9l5 3-5 3z",
    "audio": "M3 10v4m4-8v12m5-15v18m5-15v12m4-8v4",
    "music": "M9 18V5l11-2v13M9 18a3.3 2.7 0 1 1-6.6 0 3.3 2.7 0 1 1 6.6 0M20 16a3.3 2.7 0 1 1-6.6 0 3.3 2.7 0 1 1 6.6 0",
    "log": "M3 4h18v16H3zM7 9l3 3-3 3m6 0h4",
    "go": "M4 12h16m-7-7 7 7-7 7",
}


def glyph(key, color="#506585"):
    icon = QIcon()
    for state, stroke in ((QIcon.State.Off, color), (QIcon.State.On, "#1f5ae8")):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
               f'<path d="{ICONS[key]}" fill="none" stroke="{stroke}" stroke-width="1.8" '
               'stroke-linejoin="round" stroke-linecap="round"/></svg>')
        pix = QPixmap(64, 64)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        QSvgRenderer(svg.encode()).render(painter)
        painter.end()
        icon.addPixmap(pix, QIcon.Mode.Normal, state)
    return icon


class LakePage(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QPixmap(str(ROOT / "assets/lake.png"))
        self.depth = 168

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("white"))
        if self.image.isNull() or e.rect().top() > self.depth * 1.6:
            p.end()
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        width = self.width()
        h = min(width * 0.355, self.depth * 2.25)
        y = self.depth - h * 0.745
        # Extend the mist at the left edge on wide windows. Keep the sail upright.
        art_width = min(width, h * self.image.width() / self.image.height())
        # The sun lies at 57.5% of the image. Keep it clear of the centered title.
        x = max(width - art_width, width / 2 + 166 - art_width * .575)
        if x > 0:
            p.drawPixmap(QRectF(0, y, x, h), self.image, QRectF(0, 0, 16, self.image.height()))
        p.drawPixmap(QRectF(x, y, art_width, h), self.image, QRectF(self.image.rect()))
        shade = QLinearGradient(0, self.depth - 12, 0, y + h)
        shade.setColorAt(0, QColor(255, 255, 255, 0))
        shade.setColorAt(1, QColor("white"))
        p.fillRect(QRectF(0, self.depth - 12, width, h), shade)
        p.end()


class SpaceLine(QWidget):
    disk_ready = Signal(str, object)

    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.values = []
        for caption in ("预计文件", "所需空间", "磁盘可用"):
            if self.values:
                row.addSpacing(12)
            text = QLabel(caption)
            text.setObjectName("sizeCaption")
            row.addWidget(text)
            value = QLabel("暂时未知")
            value.setObjectName("sizeValue")
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setAccessibleName(caption)
            self.values.append(value)
            row.addWidget(value)
        row.addStretch()
        self.path = ""
        self.needed = None
        self.free = None
        self.disk_ready.connect(self.show_free)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.check_disk)
        self.hide()

    def set_path(self, path):
        if self.path != path:
            self.path = path
            self.show_free(path, None)
        self.delay.start(180)

    def check_disk(self):
        path = self.path
        if not path:
            return

        def check():
            try:
                folder = Path(path).expanduser()
                free = shutil.disk_usage(folder).free if folder.is_dir() else None
            except (OSError, ValueError, RuntimeError):
                free = None
            try:
                self.disk_ready.emit(path, free)
            except RuntimeError:
                pass  # Window already closed.
        QThreadPool.globalInstance().start(check)

    def show_free(self, path, free):
        if self.path != path:
            return
        self.free = free
        self.values[2].setText(display_bytes(free))
        self.values[2].setStyleSheet("color:#bc411e" if free is not None and self.needed and free < self.needed else "")

    def show_estimate(self, w):
        self.setVisible(w.info is not None)
        if w.info is None:
            return
        mode = w.mode.currentData()
        size, self.needed = estimate_sizes(w.info, mode, w.quality.resolved() if mode == "video" else None)
        self.values[0].setText(display_bytes(size))
        self.values[1].setText(display_bytes(self.needed))
        self.show_free(self.path, self.free)
        self.set_path(w.directory.text())
        self.setToolTip("MP3 使用可变码率，转换后才能确定大小。" if mode == "mp3" and not size else
                        "按当前格式估算，所需空间包括临时文件和 64 MB 预留。来源未提供大小时显示暂时未知。")


class QualityButtons(QWidget):
    """Exclusive choices. Keep the original selection when switching to audio and back."""
    def __init__(self, note):
        super().__init__()
        self.note = note
        self.group = QButtonGroup(self)
        self.group.idClicked.connect(self.show_detail)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)
        self.clear()

    def clear(self):
        for button in self.group.buttons():
            self.group.removeButton(button)
            self.grid.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.options = []
        self.hide()
        self.setEnabled(False)

    def set_options(self, choices):
        self.clear()
        self.options = [None, *choices]
        columns = min(5, len(self.options))
        for i, choice in enumerate(self.options):
            button = PressButton(choice.label if choice else "最佳可用")
            button.installEventFilter(self.window().motion)
            button.setObjectName("qualityOption")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(44)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setToolTip(choice.detail if choice else "自动选择可用的最高画质")
            self.group.addButton(button, i)
            button.setChecked(i == 0)
            self.grid.addWidget(button, i // columns, i % columns)
        for col in range(5):
            self.grid.setColumnStretch(col, int(col < columns))

    def count(self):
        return len(self.options)

    def currentData(self):
        i = self.group.checkedId()
        return self.options[i] if i >= 0 else None

    def resolved(self):
        return self.currentData() or (self.options[1] if len(self.options) > 1 else None)

    def show_detail(self):
        choice = self.resolved()
        if choice and self.group.checkedId() == 0:
            if len(self.options) == 2:
                self.note.setText(f"当前已确认 {choice.name}　{choice.detail.replace('实际画面', '预计画面')}")
                return
            self.note.setText(f"最佳可用 · 来源标注 {choice.name}　{choice.detail.replace('实际画面', '预计画面')}")
        else:
            self.note.setText(choice.detail if choice else "来源未提供可选分辨率，将由下载引擎自动选择。")


class CenteredScroll(QScrollArea):
    def fit_content(self):
        if not hasattr(self, "content"):
            return
        page = self.widget()
        if isinstance(page, LakePage):
            depth = max(102, min(224, round(self.viewport().width() * .15),
                                 round(self.window().height() * .207), self.window().height() - 438))
            if page.depth != depth:
                page.depth = depth
                page.banner.setFixedHeight(depth)
                page.update()
        width = max(600, min(920, self.viewport().width()-64))
        # Reserve room inside the parent for the input card's shadow.
        width += self.content.layout().contentsMargins().left() * 2
        self.content.setFixedWidth(width)
        layout = self.content.layout()
        # Qt word wrapping needs height-for-width; using a centred size hint alone
        # squeezed the settings page and clipped wrapped Chinese descriptions.
        height = max(layout.minimumSize().height(), layout.totalHeightForWidth(width))
        self.content.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_content()


def build_ui(w):
    # Imported here to preserve the original window's backend and test seams.
    from app.main import button, plain
    from PySide6.QtGui import QIcon

    def import_button(slot):
        control = button("手动导入文件…", slot)
        control.setIcon(QIcon(str(ROOT / "assets/cookie-folder.svg")))
        return control

    def label(text, name="muted"):
        v = plain(text)
        v.setObjectName(name)
        return v

    def line():
        v = QFrame()
        v.setObjectName("separator")
        v.setFixedHeight(1)
        return v

    def scroll_page(page=None):
        page, area = page or QWidget(), CenteredScroll()
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setWidget(page)
        layout = QVBoxLayout(page)
        inset = 22 if isinstance(page, LakePage) else 0
        layout.setContentsMargins(32-inset, 0 if inset else 22, 32-inset, 26)
        layout.setSpacing(0)
        content = QWidget()
        layout.addWidget(content, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()
        body = QVBoxLayout(content)
        body.setContentsMargins(inset, 0, inset, 0)
        body.setSpacing(16)
        area.content = content
        QTimer.singleShot(0, area.fit_content)
        return area, body

    root = QWidget()
    w.motion = MotionPolicy(w)
    root.setObjectName("appRoot")
    w.setCentralWidget(root)
    shell = QVBoxLayout(root)
    shell.setContentsMargins(0, 0, 0, 0)
    shell.setSpacing(0)
    header = QWidget()
    header.setObjectName("appHeader")
    header.setFixedHeight(66)
    head = QHBoxLayout(header)
    head.setContentsMargins(32, 10, 32, 10)
    icon = QLabel()
    icon.setPixmap(QPixmap(str(ROOT / "assets/app.png")).scaled(38, 38, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    icon.setFixedSize(40, 40)
    head.addWidget(icon)
    head.addSpacing(4)
    head.addWidget(label("拾光视频下载器", "brand"))
    head.addSpacing(5)
    badge = label(f"v{VERSION}", "variant")
    badge.setWordWrap(False)
    head.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
    head.addStretch()
    w.tabs = MotionTabs()
    head.addWidget(w.tabs.nav)
    shell.addWidget(header)
    shell.addWidget(line())
    shell.addWidget(w.tabs, 1)

    lake = LakePage()
    lake.banner = QWidget()
    lake.banner.setFixedHeight(lake.depth)
    titles = QVBoxLayout(lake.banner)
    titles.setContentsMargins(0, 0, 0, 0)
    titles.setSpacing(10)
    titles.addStretch()
    heading = label("粘贴链接，保存这一刻", "heading")
    heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
    titles.addWidget(heading)
    subtitle = label("视频或声音，留在你的电脑里。", "lakeCaption")
    subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
    titles.addWidget(subtitle)
    titles.addStretch()
    download, outer = scroll_page(lake)
    outer.setSpacing(12)
    intro = QVBoxLayout()
    intro.setSpacing(0)
    intro.addWidget(lake.banner)
    card = QFrame()
    card.setObjectName("composer")
    shadow = QGraphicsDropShadowEffect(card)
    shadow.setOffset(0, 5)
    shadow.setBlurRadius(24)
    shadow.setColor(QColor(23, 57, 105, 32))
    card.setGraphicsEffect(shadow)
    compose = QVBoxLayout(card)
    compose.setContentsMargins(18, 12, 18, 14)
    compose.setSpacing(6)
    entry = QHBoxLayout()
    link = QLabel()
    link.setPixmap(glyph("link").pixmap(20, 20))
    link.setContentsMargins(0, 9, 0, 0)
    entry.addWidget(link, 0, Qt.AlignmentFlag.AlignTop)
    from app.link_input import LinkInput
    w.input = LinkInput()
    w.input.setObjectName("linkInput")
    w.input.setAccessibleName("视频链接或分享文案")
    w.input.setPlaceholderText("粘贴链接自动解析，或输入网址后按回车")
    w.input.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    w.input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    w.input.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    w.input.setFixedHeight(46)
    entry.addWidget(w.input, 1)
    w.paste_btn = button("粘贴", lambda: paste(w))
    w.paste_btn.setIcon(glyph("paste"))
    w.paste_btn.setObjectName("paste")
    entry.addWidget(w.paste_btn)
    w.clear_btn = button("清空", w.clear_input)
    entry.addWidget(w.clear_btn)
    w.parse_cancel = button("取消解析", w.cancel_parse)
    w.parse_cancel.setEnabled(False)
    w.parse_cancel.hide()
    entry.addWidget(w.parse_cancel)
    w.parse_btn = button("解析链接", w.parse)
    w.parse_btn.setObjectName("primary")
    entry.addWidget(w.parse_btn)
    w.parse_btn.setIcon(glyph("go", "#ffffff"))
    w.parse_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    compose.addLayout(entry)
    row = QHBoxLayout()
    from app.batch import Batch, run_batch
    w.sites_row = QWidget()
    shortcuts = QHBoxLayout(w.sites_row)
    shortcuts.setContentsMargins(0, 0, 0, 0)
    shortcuts.setSpacing(6)
    for name, short in (("抖音","抖音"),("哔哩哔哩","B 站"),("小红书","小红书"),("YouTube","YouTube"),("TikTok","TikTok")):
        chip = button(short, lambda checked=False, site=name: paste(w, site))
        chip.setToolTip("粘贴并解析" + name + "链接")
        chip.setObjectName("shortcut")
        shortcuts.addWidget(chip)
    row.addWidget(w.sites_row)
    w.batch_btn = button("批量粘贴  ▾", lambda: run_batch(w))
    w.batch_btn.setObjectName("shortcut")
    row.addWidget(w.batch_btn)
    row.addStretch()
    w.source = label("")
    w.source.setStyleSheet("color:#14735c;font-size:12px;")
    row.addWidget(w.source)
    compose.addLayout(row)
    intro.addWidget(card)
    outer.addLayout(intro)
    w.notice = label("支持网址和分享文案。批量解析请每行粘贴一条链接，最多 50 条。", "notice")
    w.notice.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    outer.addWidget(w.notice)
    from app.sites import site_for
    actions = QHBoxLayout()
    w.web_hint = button("打开网站验证", lambda: w.change_session(site_for(w.parsed_url), web=True))
    w.web_hint.setObjectName("primary")
    w.session_hint = import_button(lambda: w.change_session(site_for(w.parsed_url), retry=True))
    w.open_post = button("浏览器打开作品", w.open_post_page)
    for action in (w.web_hint, w.session_hint, w.open_post):
        action.hide()
        actions.addWidget(action)
    actions.addStretch()
    outer.addLayout(actions)

    w.info_box = QWidget()
    info = QHBoxLayout(w.info_box)
    info.setContentsMargins(0, 8, 0, 8)
    info.setSpacing(18)
    w.cover = label("暂无封面")
    w.cover.setFixedSize(140, 79)
    w.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
    w.cover.setStyleSheet("background:#f3f5f8;border-radius:8px;color:#596579;")
    info.addWidget(w.cover)
    texts = QVBoxLayout()
    w.title = label("解析后显示视频信息", "title")
    w.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    w.meta = label("作者、时长与来源以解析结果为准")
    texts.addWidget(w.title)
    texts.addWidget(w.meta)
    info.addLayout(texts, 1)
    w.info_box.hide()
    outer.addWidget(w.info_box)
    w.result_reveal = Reveal(w.info_box)
    w.cover_reveal = Reveal(w.cover)

    w.mode_strip = ModeStrip()
    modes = QHBoxLayout(w.mode_strip)
    modes.setContentsMargins(4, 4, 4, 4)
    modes.setSpacing(4)
    w.mode = QComboBox()
    for text, value in (("完整视频（画面＋声音）", "video"), ("原始音频", "audio"), ("转换 MP3", "mp3")):
        w.mode.addItem(text, value)
    w.mode.hide()
    w.batch = Batch(w)
    w.batch.hide()
    compose.addWidget(w.batch)
    outer.addWidget(w.mode)
    w.mode_buttons = []
    w.mode_group = QButtonGroup(w)
    w.mode_group.setExclusive(True)
    for i, text in enumerate(("完整视频", "原始音频", "转换 MP3")):
        b = button(text, lambda checked=False, index=i: w.mode.setCurrentIndex(index))
        b.setObjectName("modeTab")
        b.setIcon(glyph(("clip", "audio", "music")[i]))
        b.setCheckable(True)
        w.mode_group.addButton(b)
        b.setChecked(i == 0)
        w.mode_buttons.append(b)
        modes.addWidget(b, 1)
    outer.addWidget(w.mode_strip)
    w.mode_note = label("包含画面与声音，同清晰度优先 MP4；必要时使用兼容的其他容器。")
    w.quality = QualityButtons(w.mode_note)
    outer.addWidget(w.quality)
    choices = QHBoxLayout()
    notes = QVBoxLayout()
    notes.setSpacing(5)
    notes.addWidget(w.mode_note)
    w.space_line = SpaceLine()
    notes.addWidget(w.space_line)
    choices.addLayout(notes, 1)
    w.add_btn = button("加入下载队列", w.add_task)
    w.add_btn.setObjectName("primary")
    w.add_btn.setEnabled(False)
    choices.addWidget(w.add_btn)
    outer.addLayout(choices)
    outer.addWidget(line())
    queue_head = QHBoxLayout()
    queue_head.addWidget(label("下载队列", "queueTitle"))
    w.queue_badge = label("0", "count")
    w.queue_badge.setWordWrap(False)
    queue_head.addWidget(w.queue_badge, 0, Qt.AlignmentFlag.AlignVCenter)
    queue_head.addStretch()
    w.task_count = label("按顺序下载")
    w.task_count.setWordWrap(False)
    queue_head.addWidget(w.task_count)
    outer.addLayout(queue_head)
    w.queue_empty = QWidget()
    empty = QVBoxLayout(w.queue_empty)
    empty.setContentsMargins(8, 0, 8, 6)
    empty.setSpacing(4)
    folder = QLabel()
    folder.setPixmap(QPixmap(str(ROOT / "assets/folder.png")).scaledToWidth(
        148, Qt.TransformationMode.SmoothTransformation))
    empty.addWidget(folder, 0, Qt.AlignmentFlag.AlignHCenter)
    for text, name in (("还没有下载任务", "emptyTitle"), ("解析一个链接，选择保存方式后加入队列。", "muted")):
        hint = label(text, name)
        hint.setWordWrap(False)
        empty.addWidget(hint, 0, Qt.AlignmentFlag.AlignHCenter)
    outer.addWidget(w.queue_empty)
    w.tree = QTreeWidget()
    w.status_painter = StatusPainter(w.tree)
    w.tree.setItemDelegateForColumn(2, w.status_painter)
    w.tree.setHeaderLabels(["下载任务", "模式", "状态", "进度", "速度", "剩余时间"])
    w.tree.setRootIsDecorated(False)
    w.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    w.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for col, width in ((1, 82), (2, 70), (3, 100), (4, 82), (5, 70)):
        w.tree.setColumnWidth(col, width)
    w.tree.setMinimumHeight(145)
    w.tree.setMaximumHeight(250)
    w.tree.itemSelectionChanged.connect(w.show_logs)
    w.tree.hide()
    outer.addWidget(w.tree)
    controls = QHBoxLayout()
    w.cancel_task_btn = button("取消 / 移除", w.cancel_selected)
    w.retry_task_btn = button("重试", w.retry_selected)
    w.open_task_btn = button("打开所在文件夹", w.open_selected)
    for b in (w.cancel_task_btn, w.retry_task_btn, w.open_task_btn):
        controls.addWidget(b)
        b.setEnabled(False)
    controls.addStretch()
    w.log_toggle = QToolButton()
    w.log_toggle.setObjectName("logButton")
    w.log_toggle.setText("展开详细日志")
    w.log_toggle.setCheckable(True)
    w.log_toggle.setMinimumHeight(44)
    w.log_toggle.toggled.connect(w.toggle_logs)
    w.log_toggle.setIcon(glyph("log"))
    w.log_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    queue_head.addSpacing(12)
    queue_head.addWidget(w.log_toggle)
    outer.addLayout(controls)
    w.logs = QPlainTextEdit()
    w.logs.setReadOnly(True)
    w.logs.setAccessibleName("已脱敏的详细日志")
    w.logs.setMaximumHeight(130)
    w.logs.hide()
    outer.addWidget(w.logs)
    w.copy_log = button("复制当前日志（已脱敏）", lambda: copy_log(w))
    w.copy_log.hide()
    outer.addWidget(w.copy_log)
    outer.addStretch()
    w.tabs.addTab(download, "下载")

    history, h = scroll_page()
    h.addWidget(label("下载记录", "heading"))
    h.addWidget(label("只保存在这台电脑上，不记录原始链接或账号信息。"))
    w.history_empty = label("还没有下载记录。完成下载后，可以在这里找到文件。", "emptyTitle")
    h.addWidget(w.history_empty)
    w.history_tree = QTreeWidget()
    w.history_tree.setHeaderLabels(["时间", "标题", "结果", "文件路径"])
    w.history_tree.setRootIsDecorated(False)
    w.history_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
    w.history_tree.setMinimumHeight(250)
    h.addWidget(w.history_tree, 1)
    hr = QHBoxLayout()
    hr.addWidget(button("打开记录所在目录", w.open_history))
    hr.addWidget(button("清空记录", w.clear_history))
    hr.addStretch()
    h.addLayout(hr)
    h.addStretch()
    w.tabs.addTab(history, "下载记录")

    settings, s = scroll_page()
    s.addWidget(label("设置与说明", "heading"))
    s.addWidget(label("保持简单，把常用偏好留在这里。"))
    w.logs_switch = Toggle("显示详细日志", bool(w.config.get("show_logs", False)))
    w.reduced_switch = Toggle("减少动效", bool(w.config.get("reduced_motion", False)))
    w.bili_switch = Toggle("B 站优先直连", bool(w.config.get("bili_direct", True)))
    w.clip_switch = Toggle("复制后自动解析", bool(w.config.get("auto_clip", True)))
    for title, note, toggle in (("复制后自动解析", "切回拾光时，只自动解析新复制的、已启用登录信息的网站视频链接。不会自动下载。", w.clip_switch),
                                ("B 站优先直连", "新解析的 B 站视频优先通过本机 IPv4 连接，不使用系统代理。关闭后跟随系统网络。", w.bili_switch),
                                ("详细日志", "在下载页展开脱敏日志，便于排查失败原因。", w.logs_switch),
                                ("减少动效", "关闭缩放、滑动和淡入效果，保留状态文字与提示。", w.reduced_switch)):
        r = QHBoxLayout()
        texts = QVBoxLayout()
        texts.addWidget(label(title, "section"))
        texts.addWidget(label(note))
        r.addLayout(texts, 1)
        r.addWidget(toggle)
        s.addLayout(r)
        s.addWidget(line())
    s.addWidget(label("网站验证与 Cookie（可选）", "section"))
    s.addWidget(label("先直接解析。网站要求验证时，可在独立窗口登录并确认。也可手动导入自己的 Netscape 格式 cookies.txt。勾选「记住登录」后下次自动恢复。可在「登录状态」逐站管理。"))
    session = QHBoxLayout()
    w.session_label = label("当前未启用 Cookie")
    session.addWidget(w.session_label, 1)
    w.verify_button = button("打开网站验证", lambda: w.change_session(web=True))
    w.verify_button.setObjectName("primary")
    session.addWidget(w.verify_button)
    session.addWidget(import_button(lambda: w.change_session()))
    w.clear_session = button("全部清除", lambda: w.change_session(clear=True))
    w.clear_session.setEnabled(False)
    session.addWidget(w.clear_session)
    s.addLayout(session)
    guide = button("如何获取 Cookie？", lambda: w.message("如何获取 Cookie？",
        "YouTube 登录后请等页面回到 YouTube，核对头像再确认。拾光不会读取日常浏览器。也可点「打开网站验证」，选择网站，在独立窗口完成验证后点「确认使用」。不需要另存文件。\n\n"
        "若网站不允许内嵌登录，可在自己的浏览器确认视频能播放，用可信的本地导出工具仅导出当前站点，选择 Netscape 格式（UTF-8 的 .txt，最多 2 MB），点「手动导入文件」，选好网站后展开文件夹，选中 .txt 并点「确定」。\n\n"
        "不要用在线转换网站，也不要把文件发给别人。用完请清除本次状态并自行删除导出的文件。"))
    s.addWidget(guide, 0, Qt.AlignmentFlag.AlignLeft)
    s.addWidget(line())
    s.addWidget(label("版本与更新", "section"))
    w.version_label = label(f"软件版本：{VERSION}　｜　解析引擎：读取中")
    s.addWidget(w.version_label)
    updates = QHBoxLayout()
    w.check_btn = button("检查引擎更新", lambda: w.update_engine(False))
    w.update_btn = button("下载并更新引擎", lambda: w.update_engine(True))
    updates.addWidget(w.check_btn)
    updates.addWidget(w.update_btn)
    updates.addStretch()
    s.addLayout(updates)
    w.update_label = label("从 yt-dlp 官方 GitHub 获取更新，验证 SHA-256 后替换；失败保留原版本。")
    s.addWidget(w.update_label)
    s.addWidget(line())
    s.addWidget(label("临时文件与续传", "section"))
    s.addWidget(label("取消或失败后，临时文件保存在下载目录的 .videodesk-temp 中。同一会话内重试会复用可用文件，能否续传由来源决定。关闭后不自动恢复队列。"))
    s.addWidget(button("清理当前保存目录的临时文件…", w.clean_temp), 0, Qt.AlignmentFlag.AlignLeft)
    s.addWidget(line())
    s.addWidget(label("平台与隐私", "section"))
    s.addWidget(label("引擎支持不代表每个链接都可用。登录、风控、地区、网络、付费及 DRM 限制可能阻止下载。本版不读取日常浏览器账号，不下载正在直播的内容或整个播放列表。"))
    s.addWidget(button("打开中文说明与测试记录", lambda: open_docs()), 0, Qt.AlignmentFlag.AlignLeft)
    s.addWidget(label("设置与下载记录目录：" + str(DATA)))
    s.addStretch()
    w.tabs.addTab(settings, "设置与说明")
    for tab, key in zip(w.tabs.buttons, ("home", "time", "settings")):
        tab.setIcon(glyph(key))
        tab.setIconSize(QSize(17, 17))
    login, panel = scroll_page()
    panel.addWidget(label("登录状态", "heading"))
    panel.addWidget(label("勾选「记住登录」后，本站 Cookie 会在当前 Windows 账户下加密保存。取消勾选只保留本次登录。网站验证过期后需重新登录。"))
    grid = QGridLayout()
    grid.setSpacing(14)
    panel.addLayout(grid)
    w.login_cards = {}
    w.remember_boxes = {}
    w.sign_buttons = {}
    from app.sites import SITES
    names = ["抖音", "TikTok", "哔哩哔哩", "小红书", "Instagram", "YouTube"]
    names.extend(site for site in SITES if site not in names)
    for i, site in enumerate(names):
        tile = QFrame()
        tile.setObjectName("siteTile")
        layout = QVBoxLayout(tile)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)
        top = QHBoxLayout()
        dot = QFrame()
        dot.setFixedSize(10, 10)
        top.addWidget(dot)
        top.addWidget(label(site, "title"), 1)
        if site == "抖音":
            top.addWidget(label("推荐网页登录", "variant"))
        elif site == "YouTube":
            top.addWidget(label("独立窗口登录", "variant"))
        layout.addLayout(top)
        state = label("")
        details = QHBoxLayout()
        details.addWidget(state, 1)
        remember = QCheckBox("记住登录")
        remember.setToolTip("登录或导入后可更改。共用 Windows 账号请勿勾选。")
        remember.clicked.connect(lambda value, name=site: w.toggle_remember(name, value))
        w.remember_boxes[site] = remember
        details.addWidget(remember)
        layout.addLayout(details)
        actions = QHBoxLayout()
        sign = button("登录", lambda checked=False, name=site: w.change_session(name, web=True))
        sign.setObjectName("paste")
        w.sign_buttons[site] = sign
        actions.addWidget(sign)
        actions.addWidget(button("导入文件", lambda checked=False, name=site: w.change_session(name)))
        actions.addStretch()
        clear = button("清除", lambda checked=False, name=site: w.change_session(name, clear=True))
        actions.addWidget(clear)
        layout.addLayout(actions)
        grid.addWidget(tile, i//2, i%2)
        w.login_cards[site] = dot, state, clear
        w.card_state(site, "未启用")
    panel.addStretch()
    w.tabs.addTab(login, "登录状态")
    w.tabs.nav_layout.setSpacing(14)
    w.content_pages = (download, history, settings, login)

    shell.addWidget(line())
    footer = QWidget()
    footer.setObjectName("footer")
    path = QHBoxLayout(footer)
    path.setContentsMargins(32, 10, 32, 10)
    directory_icon = QLabel()
    directory_icon.setPixmap(glyph("folder").pixmap(19, 19))
    path.addWidget(directory_icon)
    path.addWidget(label("保存到", "fieldLabel"))
    w.directory = QLineEdit(w.config.get("directory", str(Path.home() / "Downloads")))
    w.directory.setAccessibleName("下载保存目录")
    w.directory.setMinimumWidth(120)
    w.directory.editingFinished.connect(w.save_settings)
    w.directory.textChanged.connect(w.space_line.set_path)
    w.quality.group.idClicked.connect(lambda: w.space_line.show_estimate(w))
    path.addWidget(w.directory, 1)
    path.addWidget(button("选择目录", w.choose_directory))
    shell.addWidget(footer)
    w.toast = Toast(root, footer)
    w.toast.avoid = w.add_btn
    # Limit input tracking to actionable controls, avoiding a global event filter.
    for control in w.findChildren(QAbstractButton):
        control.installEventFilter(w.motion)
    w.logs_switch.toggled.connect(w.log_toggle.setChecked)
    w.log_toggle.toggled.connect(w.logs_switch.setChecked)
    w.log_toggle.toggled.connect(lambda: w.save_settings())
    w.reduced_switch.toggled.connect(lambda: apply_motion(w))
    w.bili_switch.toggled.connect(lambda: w.save_settings())
    w.clip_switch.toggled.connect(lambda: w.save_settings())
    w.mode.currentIndexChanged.connect(lambda: update_mode(w))
    w.log_toggle.setChecked(w.logs_switch.isChecked())
    apply_motion(w, save=False)
    w.ui_timer = QTimer(w)
    w.ui_timer.setInterval(120)
    w.ui_timer.timeout.connect(lambda: refresh(w))
    w.ui_timer.start()
    update_mode(w)
    w.setWindowTitle(f"拾光视频下载器 {VERSION}")
    w.resize(1120, 860)


def open_docs():
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT / "docs")))


def paste(w, site=None):
    from app.core import links
    from app.sites import site_for
    value = QApplication.clipboard().text()
    if site:
        urls = [url for url in links(value) if site_for(url) == site]
        if not urls:
            w.say(f"请复制{site}作品链接，或粘贴到输入框。")
            w.input.setFocus()
            return
        value = "\n".join(urls)
    w.receive_links(value)


def copy_log(w):
    QApplication.clipboard().setText(w.logs.toPlainText())
    w.toast.display("已复制脱敏日志")


def apply_motion(w, save=True):
    reduced = w.reduced_switch.isChecked()
    w.motion.reduced = reduced
    w.tabs.reduced = reduced
    w.toast.reduced = reduced
    if reduced:
        w.tabs.stop_transition()
        w.tabs.reset_line()
        w.toast.settle()
        w.mode_strip.snap()
        w.result_reveal.finish()
        w.cover_reveal.finish()
        w.status_painter.finish()
        for b in w.findChildren(PressButton):
            b.settle()
    for toggle in (w.logs_switch, w.reduced_switch, w.bili_switch):
        toggle.reduced = reduced
        if reduced:
            toggle.animation.stop()
            toggle.set_value(float(toggle.isChecked()))
    if save:
        w.save_settings()


def update_mode(w):
    index = w.mode.currentIndex()
    for i, b in enumerate(w.mode_buttons):
        b.setChecked(index == i)
    w.mode_strip.select(w.mode_buttons[index])
    w.mode_note.setText((
        "包含画面与声音，同清晰度优先 MP4；必要时使用兼容的其他容器。",
        "只保存声音，保留来源的原始音频编码，不进行有损转码。",
        "只保存声音并转换为 MP3；转换不会提高音源质量。"
    )[index])
    visible = w.info is not None and index == 0
    w.quality.setVisible(visible)
    w.quality.setEnabled(visible)
    if visible:
        w.quality.show_detail()
    w.space_line.show_estimate(w)


def refresh(w):
    count = len(w.tasks)
    w.queue_badge.setText(str(count))
    w.parse_cancel.setVisible(w.parse_cancel.isEnabled() and not w.batch_running)
    w.parse_btn.setVisible(not w.parse_cancel.isEnabled() or w.batch_running)
    w.sites_row.setVisible(w.width() >= 840)
    if not w.batch_running:
        w.batch_btn.setText("批量粘贴  ▾" if w.batch.isHidden() else "收起批量  ▴")
    for control in (w.cancel_task_btn, w.retry_task_btn, w.open_task_btn):
        control.setVisible(count > 0)
    w.queue_empty.setVisible(count == 0)
    w.tree.setVisible(count > 0)
    w.info_box.setVisible(not w.batch_running and (w.info is not None or w.parser is not None))
    w.history_empty.setVisible(not w.records)
    w.history_tree.setVisible(bool(w.records))
    task = w.selected_task()
    w.cancel_task_btn.setEnabled(bool(task and (task.state == "等待" or task is w.active)))
    w.retry_task_btn.setEnabled(bool(task and task.state in ("失败", "已取消")))
    w.open_task_btn.setEnabled(task is not None)
    for page in w.content_pages:
        page.fit_content()
    if w.toast.isVisible() and w.toast.amount == 1:
        w.toast.move(w.toast.target_pos())


STYLE = """
QWidget {font-family:'Microsoft YaHei UI','Segoe UI';font-size:14px;color:#202b3b;}
QMainWindow,QWidget#appRoot,QScrollArea,QScrollArea>QWidget>QWidget {background:#ffffff;}
QWidget#appHeader,QWidget#footer {background:#fff;}
QLabel {background:transparent;}
QLabel#sizeCaption {font-size:13px;color:#536783;}
QLabel#sizeValue {font-size:13px;font-weight:600;color:#223a60;}
QLabel#brand {font-size:16px;font-weight:600;color:#17253b;}
QLabel#variant {font-size:12px;font-weight:500;color:#2558be;background:#eef4ff;border-radius:6px;padding:4px 8px;}
QLabel#heading {font-size:28px;font-weight:700;color:#17253b;padding-top:3px;}
QLabel#lakeCaption {color:#142d4e;font-size:13px;font-weight:500;}
QLabel#title {font-size:16px;font-weight:600;color:#17253b;}
QLabel#section,QLabel#fieldLabel {font-weight:600;color:#253248;}
QLabel#muted {color:#596579;font-size:13px;}
QLabel#queueTitle {font-size:18px;font-weight:600;color:#172b4b;}
QLabel#count {font-size:13px;font-weight:600;color:#37527c;background:#ebf1fb;border-radius:8px;padding:2px 7px;}
QLabel#emptyTitle {color:#223856;font-weight:600;font-size:15px;padding:2px;}
QFrame#siteTile {background:#f8faff;border:1px solid #e1e8f3;border-radius:15px;}
QFrame#siteTile QPushButton {padding:6px 12px;font-size:13px;border-radius:8px;}
QPushButton#shortcut {padding:5px 10px;border-radius:8px;color:#395475;background:#f2f6fc;border:1px solid #edf2f9;font-size:12px;}
QPushButton#shortcut:hover {color:#1856d8;border-color:#b1ccff;background:#e9f1ff;}
QFrame#composer {background:#fff;border-radius:16px;}
QPlainTextEdit#linkInput {placeholder-text-color:#536783;font-size:15px;padding:4px;background:#fff;border:1px solid transparent;border-radius:7px;}
QPlainTextEdit#linkInput:focus {border-color:#6995df;}
QPushButton#paste {background:#f0f5fc;border-color:#f0f5fc;color:#34527c;}
QPushButton#paste:hover,QPushButton#paste:focus {background:#e7efff;border-color:#92b1eb;}
QToolButton#logButton {background:transparent;border:1px solid transparent;padding:5px 8px;color:#456087;}
QToolButton#logButton:hover,QToolButton#logButton:focus {background:#eff5ff;border-color:#b8c9e5;}
QLabel#notice {color:#596579;font-size:13px;padding:2px 0;}
QLabel#notice[error=true] {color:#a53027;}
QFrame#separator {background:#e8ecf1;border:none;}
QPlainTextEdit,QLineEdit,QComboBox {background:#f9fafc;border:1px solid #dfe5ee;border-radius:10px;padding:10px;selection-background-color:#dae8ff;}
QPlainTextEdit:focus,QLineEdit:focus,QComboBox:focus {background:#fff;border:1px solid #5985da;}
QComboBox {min-height:22px;padding:6px 12px;border-radius:8px;}
QComboBox::drop-down {width:26px;border:none;}
QComboBox:disabled {color:#6c7789;background:#f5f7fa;border-color:#e7eaf0;}
QPushButton,QToolButton {min-height:22px;padding:10px 16px;border:1px solid #dfe5ee;border-radius:8px;background:white;color:#3c4c64;}
QPushButton:hover,QToolButton:hover {background:#f3f6fc;border-color:#b8c9e5;}
QPushButton:focus,QToolButton:focus {border:1px solid #5985da;}
QPushButton:disabled,QToolButton:disabled {color:#818b9a;background:#f7f8fa;border-color:#edf0f4;}
QPushButton#primary {background:#1f5ae8;border-color:#1f5ae8;color:white;font-weight:600;}
QPushButton#primary:hover {background:#174bd0;border-color:#174bd0;}
QPushButton#primary:disabled {background:#e8edf6;border-color:#e8edf6;color:#63728b;}
QPushButton#navTab {background:transparent;border:none;color:#596579;padding:8px 0;}
QPushButton#navTab:checked {color:#1f5ae8;font-weight:600;}
QPushButton#navTab:focus {background:#f2f6ff;}
QPushButton#modeTab {background:transparent;border:1px solid transparent;color:#52647f;}
QPushButton#modeTab:hover {color:#1f5ae8;}
QPushButton#modeTab:checked {color:#154dcc;font-weight:600;}
QPushButton#modeTab:focus {border:1px solid #5985da;}
QPushButton#qualityOption {background:white;border:1px solid #95baff;border-radius:8px;padding:8px 6px;color:#1d58cb;font-size:15px;}
QPushButton#qualityOption:hover {background:#f1f6ff;border-color:#457ce0;}
QPushButton#qualityOption:checked {background:#e8f0ff;color:#134bbd;border:2px solid #2965db;font-weight:600;}
QPushButton#qualityOption:focus {border:2px solid #143a79;}
QTreeWidget {background:#fff;alternate-background-color:#f9fafc;border:1px solid #e8ecf1;border-radius:8px;padding:4px;selection-background-color:#ecf2ff;selection-color:#17253b;}
QTreeWidget::item {min-height:34px;padding:2px;}
QHeaderView::section {background:#f8f9fc;border:none;color:#596579;padding:8px;font-size:12px;}
QProgressBar {border:none;border-radius:4px;text-align:center;background:#edf1f8;min-height:18px;font-size:12px;}
QProgressBar::chunk {background:#b8cffc;border-radius:4px;}
QScrollBar:vertical {background:#fafbfd;width:9px;margin:0;}
QScrollBar::handle:vertical {background:#d9e0ea;min-height:30px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:none;}
"""
