"""One site and one local Netscape file in a compact Windows-style tree."""
from pathlib import Path

from PySide6.QtCore import QDir, QSize, QStandardPaths, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileSystemModel,
                               QHeaderView, QHBoxLayout, QLabel, QPushButton, QStyle,
                               QTreeView, QVBoxLayout)

from app.core import ROOT
from app.sites import SITES


class CookieTreeModel(QFileSystemModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.folder = QIcon(str(ROOT / "assets/cookie-folder.svg"))
        self.text_file = QIcon(str(ROOT / "assets/cookie-text.svg"))

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DecorationRole and index.column() == 0 and index.parent().isValid():
            return self.folder if self.isDir(index) else self.text_file
        return super().data(index, role)


class CookiePicker(QDialog):
    def __init__(self, parent, site=None):
        super().__init__(parent)
        self.setWindowTitle("选择 Cookie 文件")
        self.setSizeGripEnabled(True)
        self.setMinimumSize(440, 340)
        self.resize(570, min(515, self.screen().availableGeometry().height() - 70))
        self.setStyleSheet("""
            QDialog {background:#f5f5f5;}
            QLabel {color:#202020;}
            QTreeView {background:white; color:#1b1b1b; border:1px solid #9b9b9b;
                       padding:4px; outline:none; selection-color:#141414; selection-background-color:#cce8ff;}
            QTreeView::item {height:27px; padding-right:4px;}
            QTreeView::item:hover {background:#e5f3ff;}
            QTreeView::item:selected {background:#cce8ff; border:1px solid #76b9ed;}
            QPushButton {min-height:20px; padding:5px 13px; border:1px solid #ccc;
                         border-radius:4px; color:#1b1b1b; background:#fff;}
            QPushButton:hover {background:#edf6ff; border-color:#0078d4;}
            QPushButton:default {border-color:#0078d4;}
            QPushButton:disabled {color:#989898; border-color:#ddd; background:#fafafa;}
            QComboBox {background:white; border:1px solid #bbb; border-radius:4px; padding:4px 9px;}
            QComboBox::drop-down {width:24px; border:0;}
        """)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 16, 20, 16)
        box.setSpacing(12)
        top = QHBoxLayout()
        box.addLayout(top)
        self.site = QComboBox()
        self.site.addItems(list(SITES))
        arrow = (ROOT / "assets/cookie-chevron.svg").as_posix()
        self.site.setStyleSheet(f'QComboBox::down-arrow {{image:url("{arrow}"); width:13px; height:10px;}}')
        if site:
            self.site.setCurrentText(site)
            self.site.hide()
            top.addWidget(QLabel(f"请选择{site}的 Cookie 文件（.txt）"))
        else:
            top.addWidget(QLabel("网站"))
            self.site.setAccessibleName("使用 Cookie 的网站")
            self.site.setMinimumWidth(140)
            top.addWidget(self.site)
            top.addStretch()
            top.addWidget(QLabel("请选择 Cookie 文件（.txt）"))
        self.model = CookieTreeModel(self)
        self.model.setReadOnly(True)
        self.model.setFilter(QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.Drives | QDir.Filter.NoDotAndDotDot)
        self.model.setNameFilters(["*.txt"])
        self.model.setNameFilterDisables(False)
        self.tree = QTreeView()
        self.tree.setAccessibleName("浏览文件夹和文本文件")
        self.tree.setModel(self.model)
        self.tree.setHeaderHidden(True)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setMinimumSectionSize(345)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(20)
        self.tree.setIconSize(QSize(18, 18))
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        for col in range(1, self.model.columnCount()):
            self.tree.hideColumn(col)
        self.model.setRootPath("")
        box.addWidget(self.tree, 1)
        bottom = QHBoxLayout()
        box.addLayout(bottom)
        locations = QStandardPaths.StandardLocation
        desktop = self.style().standardIcon(QStyle.StandardPixmap.SP_DesktopIcon)
        for text, location, symbol in (("桌面", locations.DesktopLocation, desktop),
                                       ("下载", locations.DownloadLocation, self.model.folder)):
            button = QPushButton(symbol, text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, dest=location: self.jump(QStandardPaths.writableLocation(dest)))
            bottom.addWidget(button)
        bottom.addStretch()
        self.remember = QCheckBox("记住登录")
        self.remember.setToolTip("加密保存本站 Cookie，下次自动恢复。取消勾选后导入会替换原登录且仅本次有效。")
        bottom.addWidget(self.remember)
        self.ok = QPushButton("确定")
        self.ok.setDefault(True)
        self.ok.setEnabled(False)
        self.ok.clicked.connect(self.accept)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        for button in (self.ok, cancel):
            button.setMinimumWidth(72)
            bottom.addWidget(button)
        self.tree.selectionModel().currentChanged.connect(self.update_choice)
        self.tree.doubleClicked.connect(self.open_item)
        self.tree.setFocus()

    def jump(self, path):
        index = self.model.index(path)
        if not index.isValid():
            return
        self.tree.setCurrentIndex(index)
        self.tree.expand(index)
        self.tree.scrollTo(index, QAbstractItemView.ScrollHint.PositionAtTop)
        self.tree.setFocus()

    def selected_file(self):
        index = self.tree.currentIndex()
        if index.isValid() and not self.model.isDir(index):
            path = self.model.filePath(index)
            if Path(path).suffix.lower() == ".txt":
                return path
        return None

    def update_choice(self):
        self.ok.setEnabled(bool(self.selected_file()))

    def open_item(self, index):
        if not self.model.isDir(index):
            self.accept()

    def accept(self):
        if self.selected_file():
            super().accept()


def choose_cookie_file(parent, site):
    picker = CookiePicker(parent, site)
    try:
        if picker.exec() == QDialog.DialogCode.Accepted:
            return picker.site.currentText(), picker.selected_file(), picker.remember.isChecked()
        return site, None, False
    finally:
        picker.deleteLater()
