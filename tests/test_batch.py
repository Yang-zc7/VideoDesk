import json
from PySide6.QtCore import QTimer, QEventLoop
from PySide6.QtWidgets import QApplication
from app import main
from app.batch import Batch, candidates


def test_unique_links():
    urls, invalid, duplicates = candidates("https://www.douyin.com/?modal_id=12345678901\nbad\nhttps://www.douyin.com/video/12345678901")
    assert len(urls) == invalid == duplicates == 1


def test_separate_sites_and_batch(monkeypatch):
    app = QApplication.instance() or QApplication([])
    w = main.Window()
    w.apply_session("YouTube", b"first")
    w.apply_session("Vimeo", b"second")
    assert w.session_for("https://youtube.com/v") == b"first"
    assert w.session_for("https://vimeo.com/1") == b"second"
    assert not w.session_for("https://example.org")
    calls = []
    added = []
    def parse(p, program, args, timeout):
        calls.append(p.cookies)
        def end():
            if len(calls) != 2:
                p.line.emit(json.dumps({"title":"sample","url":"https://example.org/1.mp4"}))
            p.ended.emit(int(len(calls) == 2),False)
        QTimer.singleShot(5,end)
    monkeypatch.setattr(main.Process, "start", parse)
    monkeypatch.setattr(w, "add_task", lambda: added.append(w.parsed_url))
    b = Batch(w)
    b.edit.setPlainText("\n".join(f"https://example.org/{n}" for n in range(51)))
    assert not b.start.isEnabled()
    b.edit.setPlainText("https://youtu.be/abc\nhttps://vimeo.com/123\nhttps://example.org/3\nhttps://example.org/3")
    b.begin()
    loop = QEventLoop()
    timer = QTimer()
    timer.timeout.connect(lambda: None if b.running else loop.quit())
    timer.start(50)
    QTimer.singleShot(3000,loop.quit)
    loop.exec()
    assert calls == [b"first",b"second",None] and len(added)==2
    assert not b.running
    w.change_session("YouTube",clear=True)
    assert w.sessions == {"Vimeo":b"second"}
    w.version_process.shutdown()
    w.close()
    assert not w.sessions
    app.processEvents()



def test_focus_paste_and_no_duplicate_requests(monkeypatch):
    from PySide6.QtCore import Qt, QMimeData
    from PySide6.QtTest import QTest
    from app import link_input
    app = QApplication.instance() or QApplication([])
    w = main.Window()
    w.show()
    w.clip_switch.setChecked(True)
    w.apply_session("Vimeo", b"synthetic")
    hits = []
    monkeypatch.setattr(w, "parse", lambda: hits.append(w.input.toPlainText()))
    seq = [w.clip_sequence + 1]
    monkeypatch.setattr(link_input, "clipboard_sequence", lambda: seq[0])
    clipboard = QMimeData()
    monkeypatch.setattr(QApplication, "clipboard", lambda: clipboard)
    clipboard.setText("https://vimeo.com/123")
    w.application_changed(Qt.ApplicationState.ApplicationActive)
    QTest.qWait(180)
    assert hits == ["https://vimeo.com/123"] and not w.tasks
    w.application_changed(Qt.ApplicationState.ApplicationActive)
    seq[0] += 1
    clipboard.setText("https://unknown.invalid/123")
    w.application_changed(Qt.ApplicationState.ApplicationActive)
    seq[0] += 1
    w.clip_switch.setChecked(False)
    clipboard.setText("https://vimeo.com/234")
    w.application_changed(Qt.ApplicationState.ApplicationActive)
    QTest.qWait(170)
    assert len(hits)==1
    w.input.insertFromMimeData(clipboard)
    QTest.qWait(170)
    assert hits[-1]=="https://vimeo.com/234"
    clipboard.setText("https://vimeo.com/123\nhttps://vimeo.com/456")
    w.paste_btn.click()
    QTest.qWait(150)
    assert len(hits)==2 and w.batch.isVisible() and len(w.batch.urls)==2
    assert not QApplication.activeModalWidget()
    w.version_process.shutdown()
    w.close()
    app.processEvents()


def test_stop_inline_batch(monkeypatch):
    from PySide6.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    w = main.Window()
    w.show()
    calls = []
    monkeypatch.setattr(main.Process, "start", lambda p, program, args, timeout: calls.append(args[-1]))
    monkeypatch.setattr(main.Process, "cancel", lambda p: p.ended.emit(-1,True))
    w.receive_links("https://vimeo.com/1\nhttps://vimeo.com/2")
    w.batch.start.click()
    assert w.batch.running and not w.input.isEnabled()
    w.batch.stop.click()
    QTest.qWait(350)
    assert calls==["https://vimeo.com/1"] and not w.batch.running and not w.tasks
    assert w.input.isEnabled()
    w.version_process.shutdown()
    w.close()
    app.processEvents()
