"""Selected native UI: layout, rapid actions, persisted preferences, real feedback."""
import pytest
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QFontDatabase, QFontMetrics
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from app import main as ui
from app.core import read_json, DATA


@pytest.fixture
def white():
    app = QApplication.instance() or QApplication([])
    for name in ('msyh.ttc', 'msyhbd.ttc', 'msyhl.ttc'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/' + name)
    app.setStyle('Fusion')
    app.setStyleSheet(ui.STYLE)
    w = ui.Window()
    w.resize(1120, 860)
    w.show()
    QTest.qWait(160)
    yield app, w
    w.closing = True
    w.version_process.shutdown()
    w.close()
    app.processEvents()


def test_wide_layout_and_wrapped_settings_are_not_clipped(white):
    _, w = white
    w.tabs.setCurrentIndex(2)
    QTest.qWait(350)
    assert w.content_pages[2].content.width() == 920
    for size in ((1120, 860), (760, 480)):
        w.resize(*size)
        QTest.qWait(180)
        page = w.content_pages[2]
        assert page.horizontalScrollBar().maximum() == 0
        assert page.content.width() >= 680
        for label in page.content.findChildren(QLabel):
            if not label.text() or not label.wordWrap():
                continue
            needed = QFontMetrics(label.font()).boundingRect(
                QRect(0, 0, label.contentsRect().width(), 10000),
                int(Qt.TextFlag.TextWordWrap), label.text()).height()
            assert label.contentsRect().height() >= needed, (label.text(), needed, label.height())


def test_rapid_tabs_last_choice_and_keyboard_keep_input(white):
    _, w = white
    w.reduced_switch.setChecked(False)
    w.input.setPlainText('用户正在编辑的分享文案')
    for i in (1, 2, 0, 2, 1, 0, 2):
        w.tabs.setCurrentIndex(i)
        QTest.qWait(18)
    QTest.qWait(350)
    assert w.tabs.currentIndex() == 2
    assert not w.tabs.overlays
    assert w.tabs.underline.geometry() == w.tabs.target_line()
    QTest.keyClick(w.tabs.buttons[2], Qt.Key.Key_Home)
    QTest.qWait(350)
    assert w.tabs.currentIndex() == 0
    assert w.input.toPlainText() == '用户正在编辑的分享文案'
    w.tabs.buttons[0].click()
    assert w.tabs.buttons[0].isChecked()
    assert sum(b.isChecked() for b in w.tabs.buttons) == 1


def test_switch_preferences_and_audio_mode_are_real(white):
    _, w = white
    w.reduced_switch.setChecked(False)
    w.logs_switch.setChecked(not w.logs_switch.isChecked())
    QTest.qWait(240)
    assert w.logs.isVisible() == w.logs_switch.isChecked()
    assert w.logs_switch.get_value() == float(w.logs_switch.isChecked())
    w.reduced_switch.setChecked(True)
    assert w.tabs.reduced and w.toast.reduced
    assert read_json(DATA / 'settings.json', {})['reduced_motion'] is True
    w.mode_buttons[2].click()
    w.mode_buttons[2].click()
    assert w.mode.currentData() == 'mp3'
    assert w.mode_buttons[2].isChecked()
    assert sum(b.isChecked() for b in w.mode_buttons) == 1
    assert '不会提高' in w.mode_note.text()
    assert not w.quality.isEnabled()


def test_toast_lifetime_and_persistent_error(white):
    _, w = white
    w.reduced_switch.setChecked(False)
    w.toast.display('测试真实组件时序')
    QTest.qWait(420)
    assert w.toast.isVisible()
    assert w.toast.pos().x() == w.centralWidget().width()-w.toast.width()-18
    QTest.qWait(900)
    assert 0 < w.toast.get_remaining() < .7
    w.input.setPlainText('无效输入')
    w.parse()
    QTest.qWait(1400)
    assert not w.toast.isVisible()
    assert '链接无效' in w.notice.text()
    assert w.notice.property('error')
    assert not w.add_btn.isEnabled() and not w.tasks


def test_quality_buttons_wrap_keep_selection_and_reset(white):
    from app.core import quality_options
    from app.white_ui import update_mode
    _, w = white
    w.resize(760, 480)
    w.info = {"formats":[dict(vcodec="avc1", acodec="aac", ext="mp4", height=h)
                         for h in [2160, 1440, 1080, 720, 480, 360, 240]]}
    w.quality.set_options(quality_options(w.info))
    update_mode(w)
    QTest.qWait(250)
    assert w.quality.currentData() is None
    assert w.quality.resolved().height == 2160
    assert "4K" in w.quality.note.text()
    assert w.quality.group.button(6).y() > w.quality.group.button(1).y()
    assert w.content_pages[0].horizontalScrollBar().maximum() == 0
    selected = w.quality.group.button(3)
    selected.click()
    selected.click()
    assert w.quality.currentData().height == 1080
    assert sum(b.isChecked() for b in w.quality.group.buttons()) == 1
    w.mode_buttons[1].click()
    assert w.quality.isHidden()
    w.mode_buttons[0].click()
    assert w.quality.isVisible() and selected.isChecked()
    w.input.setPlainText("https://example.org/next")
    assert w.quality.isHidden() and not w.quality.count()


@pytest.mark.parametrize("automatic", [True, False])
def test_reported_and_actual_dimensions(white, tmp_path, automatic):
    import json
    from app.core import quality_options
    _, w = white
    w.directory.setText(str(tmp_path))
    w.info = {"title": "portrait", "formats": [
        dict(vcodec="h264", acodec="aac", ext="mp4", width=576, height=1024)]}
    w.quality.set_options(quality_options(w.info))
    if not automatic:
        w.quality.group.button(1).setChecked(True)
    w.add_task()
    task = w.active = w.tasks[-1]
    assert task.automatic is automatic
    assert task.quality.width == 576
    from pathlib import Path
    Path(task.stage).mkdir(parents=True)
    task.final = str(Path(task.stage) / "media.mp4")
    Path(task.final).write_bytes(b"test")
    w.probe_output = json.dumps({"format": {"format_name": "mp4"}, "streams": [
        {"codec_type": "video", "width": 540, "height": 960}, {"codec_type": "audio"}]})
    w.probe_done(0, False)
    assert "540 × 960" in task.logs
    assert task.state == ("完成" if automatic else "失败")
    assert bool(list(tmp_path.glob("*.mp4"))) is automatic


def test_emil_mouse_feedback_and_interruption(white):
    _, w = white
    w.reduced_switch.setChecked(False)
    b = w.mode_buttons[1]
    bounds = b.geometry()
    QTest.mousePress(b, Qt.MouseButton.LeftButton)
    QTest.qWait(145)
    assert b.depth == 1 and bounds == b.geometry()
    QTest.mouseRelease(b, Qt.MouseButton.LeftButton)
    QTest.qWait(50)
    assert w.mode.currentData() == 'audio'
    x = w.mode_strip.marker.x()
    assert w.mode_buttons[0].x() < x < b.x()
    QTest.mouseClick(w.mode_buttons[2], Qt.MouseButton.LeftButton)
    assert abs(w.mode_strip.marker.x() - x) < 2
    QTest.qWait(260)
    assert w.mode.currentData() == 'mp3'
    assert w.mode_strip.marker.toRect() == w.mode_buttons[2].geometry()
    assert b.depth == 0


def test_emil_toast_retarget_resize_and_footer(white):
    _, w = white
    w.reduced_switch.setChecked(False)
    t = w.toast
    t.display("已加入下载队列")
    QTest.qWait(300)
    assert t.amount == 1 and t.geometry().bottom() < t.footer.y()
    t.display("下载完成，文件已校验并保存")
    assert t.amount == 1
    w.resize(820, 550)
    QTest.qWait(100)
    assert t.pos() == t.target_pos()
    w.reduced_switch.setChecked(True)
    assert t.isVisible() and t.amount == 1
    assert t.group.state() == t.group.State.Stopped


def test_emil_keyboard_and_reduced_motion_are_instant(white):
    _, w = white
    w.reduced_switch.setChecked(False)
    QTest.keyClick(w.tabs.buttons[0], Qt.Key.Key_End)
    assert w.tabs.currentIndex() == 3 and not w.tabs.overlays
    QTest.keyClick(w.tabs.buttons[3], Qt.Key.Key_Left)
    assert w.tabs.currentIndex() == 2 and not w.tabs.overlays
    assert w.tabs.underline.geometry() == w.tabs.target_line()
    QTest.keyClick(w.logs_switch, Qt.Key.Key_Space)
    assert w.logs_switch.get_value() == float(w.logs_switch.isChecked())
    w.reduced_switch.setChecked(True)
    QTest.mouseClick(w.tabs.buttons[0], Qt.MouseButton.LeftButton)
    QTest.mouseClick(w.mode_buttons[1], Qt.MouseButton.LeftButton)
    assert w.mode_strip.marker.toRect() == w.mode_buttons[1].geometry()
    assert not w.tabs.overlays and not w.motion.keyboard
    w.info_box.show()
    w.result_reveal.play()
    assert not w.result_reveal.isEnabled()


def test_emil_quality_immediate_data_and_reduced_motion(white):
    from app.core import quality_options
    from app.white_ui import update_mode
    _, w = white
    w.reduced_switch.setChecked(False)
    w.info = {"formats":[dict(height=h,vcodec="avc1",acodec="aac",ext="mp4") for h in (1080,720)]}
    w.quality.set_options(quality_options(w.info))
    update_mode(w)
    QTest.qWait(130)
    b = w.quality.group.button(2)
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)
    assert w.quality.currentData().height == 720
    assert b.tint.state() == b.tint.State.Running
    w.reduced_switch.setChecked(True)
    assert b.selection == 1 and w.quality.group.button(0).selection == 0
    assert b.tint.state() == b.tint.State.Stopped


def test_space_changing_quality_mode_and_directory(white, tmp_path):
    from app.core import quality_options
    from app.white_ui import update_mode
    _, w = white
    w.resize(760, 560)
    assert w.space_line.isHidden()
    w.directory.setText(str(tmp_path))
    w.info = {"formats": [
        dict(vcodec="none", acodec="aac", ext="m4a", filesize=1048576),
        dict(vcodec="avc1", acodec="none", height=360, ext="mp4", filesize=2097152),
        dict(vcodec="avc1", acodec="none", height=720, ext="mp4", filesize=5242880)]}
    w.quality.set_options(quality_options(w.info))
    update_mode(w)
    size, needed, free = w.space_line.values
    # Disk usage is queried on the worker pool, including on busy build hosts.
    for _ in range(100):
        QTest.qWait(50)
        if free.text() != "暂时未知":
            break
    assert w.space_line.isVisible() and size.text() == "6.0 MB" and needed.text() == "76.0 MB"
    assert free.text() != "暂时未知", (w.space_line.path, w.space_line.free)
    w.quality.group.button(2).click()
    assert size.text() == "3.0 MB" and needed.text() == "70.0 MB"
    w.mode_buttons[1].click()
    assert size.text() == "1.0 MB"
    w.mode_buttons[2].click()
    assert size.text() == needed.text() == "暂时未知"
    w.directory.setText(str(tmp_path / "不存在"))
    QTest.qWait(320)
    assert free.text() == "暂时未知"
    assert w.content_pages[0].horizontalScrollBar().maximum() == 0
    w.invalidate_result()
    assert w.space_line.isHidden()


def test_icon_frames_have_no_plate_and_filled_arrow():
    import struct
    from app.core import ROOT
    from PySide6.QtGui import QImage
    raw = (ROOT / "assets/app.ico").read_bytes()
    count = struct.unpack_from("<H", raw, 4)[0]
    assert count == 10
    for i in range(count):
        length, offset = struct.unpack_from("<II", raw, 6 + 16*i + 8)
        image = QImage.fromData(raw[offset:offset+length])
        n = image.width()
        assert n >= 16 and image.height() == n
        assert image.pixelColor(0, 0).alpha() == image.pixelColor(n-1, n-1).alpha() == 0
        assert image.pixelColor(n//2, n//2).alpha() > 220
        assert image.pixelColor(n//2, int(n*.80)).alpha() < 70
        assert image.pixelColor(n//2, int(n*.88)).alpha() > 150
