"""Serial analysis using the same parser and queue as the single-link form."""
from urllib.parse import urlsplit

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from app.core import links, bili_video_url
from app.sites import normalize, site_for


def candidates(text):
    result = {}
    invalid = duplicates = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        values = links(line)
        if len(values) != 1:
            invalid += 1
            continue
        url = values[0]
        key = bili_video_url(url) or normalize(url)
        if key in result:
            duplicates += 1
        result[key] = url
    return list(result.values()), invalid, duplicates


class Batch(QFrame):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.running = self.stopping = False
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 6, 0, 0)
        box.setSpacing(8)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("muted")
        box.addWidget(self.note)
        w.mode.currentIndexChanged.connect(self.mode_note)
        self.mode_note()
        self.edit = QPlainTextEdit()
        self.edit.setFixedHeight(105)
        self.edit.setPlaceholderText("在这里粘贴多条视频链接，每行一个…")
        self.edit.setStyleSheet("QPlainTextEdit {border:1px solid #d4dfef;border-radius:12px;padding:12px;background:white;}")
        box.addWidget(self.edit, 1)
        self.rows = QTreeWidget()
        self.rows.setHeaderLabels(["序号", "来源", "处理结果"])
        self.rows.setRootIsDecorated(False)
        self.rows.setColumnWidth(0, 60)
        self.rows.setColumnWidth(1, 150)
        self.rows.setFixedHeight(132)
        self.rows.hide()
        box.addWidget(self.rows, 2)
        row = QHBoxLayout()
        box.addLayout(row)
        self.status = QLabel()
        row.addWidget(self.status, 1)
        self.stop = QPushButton("停止解析")
        self.stop.hide()
        self.stop.clicked.connect(self.reject)
        row.addWidget(self.stop)
        self.start = QPushButton("逐条解析并排队")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.begin)
        row.addWidget(self.start)
        self.edit.textChanged.connect(self.count)
        self.count()

    def mode_note(self):
        mode = ["完整视频 · 最佳可用", "原始音频", "转换 MP3"][self.w.mode.currentIndex()]
        self.note.setText(f"每行一条，最多 50 条。按「{mode}」逐条解析，成功后自动下载。")

    def lock(self, running):
        self.running = self.w.batch_running = running
        for widget in (self.w.input, self.w.paste_btn, self.w.clear_btn, self.w.parse_btn,
                       self.w.sites_row, self.w.batch_btn, self.w.mode_strip, self.w.source,
                       self.w.directory, self.w.add_btn):
            widget.setEnabled(not running)
        self.w.add_btn.setEnabled(False)

    def count(self):
        self.urls, bad, dup = candidates(self.edit.toPlainText())
        n = len(self.urls)
        self.status.setText(f"{n} 条有效 · {dup} 条重复 · {bad} 行无效" + (" · 超过 50 条" if n > 50 else ""))
        self.start.setEnabled(0 < n <= 50)

    def begin(self):
        if self.running or not 0 < len(self.urls) <= 50:
            return
        if self.w.parser or self.w.updater or not self.w.check_dependencies():
            self.w.say("请先结束当前解析或更新。")
            return
        self.rows.clear()
        self.stopping = False
        self.lock(True)
        self.edit.hide()
        self.start.hide()
        self.stop.show()
        self.rows.show()
        self.i = self.added = 0
        for i, url in enumerate(self.urls):
            self.rows.addTopLevelItem(QTreeWidgetItem([str(i+1), site_for(url) or urlsplit(url).hostname, "等待解析"]))
        self.next_link()

    def next_link(self):
        if self.w.closing:
            return
        if self.stopping or self.i == len(self.urls):
            self.lock(False)
            self.stop.hide()
            self.status.setText(f"已入队 {self.added} · 未入队 {self.i-self.added} · 未处理 {len(self.urls)-self.i}")
            for j in range(self.i, len(self.urls)):
                self.rows.topLevelItem(j).setText(2, "未处理")
            self.w.invalidate_result()
            self.w.say("批量解析结束，" + self.status.text())
            return
        self.status.setText(f"正在解析 {self.i+1} / {len(self.urls)} · 已入队 {self.added}")
        self.item = self.rows.topLevelItem(self.i)
        self.item.setText(2, "解析中…")
        self.rows.scrollToItem(self.item)
        url = self.urls[self.i]
        self.w.parse(retry_url=url)
        self.check()

    def check(self):
        w = self.w
        if w.closing:
            return
        if w.parser:
            QTimer.singleShot(100, self, self.check)
            return
        before = len(w.tasks)
        if not self.stopping and w.info:
            w.add_task()
        if len(w.tasks) > before:
            self.added += 1
            result = "已入队 · " + w.tasks[-1].title
        else:
            result = "已停止" if self.stopping else w.notice.text()
        self.item.setText(2, result)
        self.item.setToolTip(2, result)
        self.i += 1
        QTimer.singleShot(60, self, self.next_link)

    def reject(self):
        if self.running:
            self.stopping = True
            self.w.cancel_parse()
            return
        self.hide()


def run_batch(w, text=None):
    panel = w.batch
    if w.batch_running or w.updater:
        return
    if text is None and not panel.isHidden():
        panel.hide()
        return
    w.invalidate_result(editing=False)
    if text is not None:
        lines = [line for line in text.splitlines() if line.strip()]
        panel.edit.setPlainText("\n".join(links(text)) if len(lines) == 1 else text)
    panel.rows.hide()
    panel.edit.show()
    panel.start.show()
    panel.count()
    panel.show()
    panel.edit.setFocus()
    w.say("确认列表后点「逐条解析并排队」。")
