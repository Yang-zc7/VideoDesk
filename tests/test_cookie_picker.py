"""Only fixture paths are opened. No files are imported until the user confirms."""
from PySide6.QtWidgets import QApplication, QDialog, QPushButton
from PySide6.QtTest import QTest

from app.cookie_picker import CookiePicker


def test_tree_filters_shortcuts_and_accepts_only_txt(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    folder = tmp_path / "测试目录"
    folder.mkdir()
    file = folder / "cookies.txt"
    file.touch()
    (folder / "other.json").touch()
    dialog = CookiePicker(None)
    dialog.tree.setRootIndex(dialog.model.setRootPath(str(tmp_path)))
    dialog.show()
    dialog.site.setCurrentText("Vimeo")
    assert not dialog.site.isHidden()
    monkeypatch.setattr("app.cookie_picker.QStandardPaths.writableLocation", lambda location: str(folder))
    for name in ("桌面", "下载"):
        next(b for b in dialog.findChildren(QPushButton) if b.text() == name).click()
        assert dialog.model.isDir(dialog.tree.currentIndex())
        assert not dialog.ok.isEnabled()
    dialog.accept()
    assert not dialog.result()
    index = dialog.model.index(str(folder))
    for _ in range(75):
        QTest.qWait(20)
        if dialog.model.rowCount(index):
            break
    assert dialog.model.rowCount(index) == 1
    dialog.tree.setCurrentIndex(dialog.model.index(0, 0, index))
    assert dialog.ok.isEnabled() and dialog.selected_file() == file.as_posix()
    dialog.ok.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    dialog.deleteLater()
    app.processEvents()


def test_fixed_site_double_click_and_cancel(tmp_path):
    app = QApplication.instance() or QApplication([])
    file = tmp_path / "FILES.TXT"
    file.touch()
    for cancel in (False, True):
        dialog = CookiePicker(None, "YouTube")
        assert dialog.site.currentText() == "YouTube" and dialog.site.isHidden()
        dialog.tree.setRootIndex(dialog.model.setRootPath(str(tmp_path)))
        dialog.show()
        QTest.qWait(120)
        item = dialog.model.index(str(file))
        dialog.tree.setCurrentIndex(item)
        if cancel:
            dialog.reject()
            assert not dialog.result()
        else:
            dialog.tree.doubleClicked.emit(item)
            assert dialog.result() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        app.processEvents()
