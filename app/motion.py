"""Qt adaptations of Motion Prompt 056 / 057 / 059.

Motion specifications: MIT (c) 2026 Shohei Ohtaki.
https://showheyohtaki.github.io/motion-prompt/
No demo cursor, fake progress, or cyclic scripted actions are used.
"""
from PySide6.QtCore import (Qt, QEvent, QPoint, QPointF, QRect, QRectF, Property, QPropertyAnimation,
                            QEasingCurve, QTimer, QSequentialAnimationGroup, QVariantAnimation, QObject)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QWidget, QPushButton, QVBoxLayout, QHBoxLayout, QStackedWidget,
                               QLabel, QFrame, QGraphicsOpacityEffect, QButtonGroup,
                               QStylePainter, QStyle, QStyleOptionButton, QGraphicsEffect, QStyledItemDelegate)


def curve(moving=False):
    c = QEasingCurve(QEasingCurve.Type.BezierSpline)
    a, b = ((.77, 0), (.175, 1)) if moving else ((.23, 1), (.32, 1))
    c.addCubicBezierSegment(QPointF(*a), QPointF(*b), QPointF(1, 1))
    return c


class MotionPolicy(QObject):
    """Remember input modality without intercepting keys or mouse events."""
    def __init__(self, window):
        super().__init__(window)
        self.reduced = self.keyboard = False

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress):
            self.keyboard = event.type() == QEvent.Type.KeyPress
        return False


def animated(widget):
    policy = getattr(widget.window(), "motion", None)
    return widget.isVisible() and not (policy and (policy.keyboard or policy.reduced))


def tween(owner, duration, on_value, moving=False):
    anim = QVariantAnimation(owner)
    anim.setDuration(duration)
    anim.setEasingCurve(curve(moving))
    anim.valueChanged.connect(on_value)
    return anim


def retarget(anim, start, end):
    anim.stop()
    anim.setStartValue(start)
    anim.setEndValue(end)
    anim.start()


class PressButton(QPushButton):
    """Paint inside fixed hit bounds so adjacent controls never move."""
    def __init__(self, text):
        super().__init__(text)
        self.depth = self.selection = 0.0
        self.press = tween(self, 115, self.set_depth)
        self.tint = tween(self, 155, self.set_selection)
        self.pressed.connect(lambda: self.press_to(1.0))
        self.released.connect(lambda: self.press_to(0.0))
        self.toggled.connect(self.select)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_depth(self, value):
        self.depth = value
        self.update()

    def set_selection(self, value):
        self.selection = value
        self.update()

    def press_to(self, target):
        if animated(self):
            retarget(self.press, self.depth, target)
        else:
            self.settle()

    def select(self, checked):
        if self.objectName() == "qualityOption":
            if animated(self):
                retarget(self.tint, self.selection, float(checked))
            else:
                self.settle()

    def settle(self):
        self.press.stop()
        self.tint.stop()
        self.set_depth(0.)
        self.set_selection(float(self.isChecked()))

    def hideEvent(self, event):
        self.settle()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QStylePainter(self)
        p.translate(self.width()/2, self.height()/2)
        scale = 1 - .03 * self.depth
        p.scale(scale, scale)
        p.translate(-self.width()/2, -self.height()/2)
        if self.objectName() != "qualityOption":
            opt = QStyleOptionButton()
            self.initStyleOption(opt)
            p.drawControl(QStyle.ControlElement.CE_PushButton, opt)
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self.selection
        base = "#f1f6ff" if self.underMouse() else "#ffffff"
        p.setBrush(mix(base, "#e8f0ff", t))
        edge = mix("#457ce0" if self.underMouse() else "#95baff", "#2965db", t)
        focus = self.hasFocus() and self.window().motion.keyboard
        p.setPen(QPen(QColor("#143a79") if focus else edge, 2 if focus else 1 + t))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)
        p.setPen(mix("#1d58cb", "#134bbd", t))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


def mix(a, b, fraction):
    return QColor(*[round(x + (y-x)*fraction)
                    for x, y in zip(QColor(a).getRgb()[:3], QColor(b).getRgb()[:3])])


class ModeStrip(QWidget):
    """A single highlight follows the selected button across the track."""
    def __init__(self):
        super().__init__()
        self.target = None
        self.marker = QRectF()
        self.slide = tween(self, 195, self.set_marker, moving=True)

    def set_marker(self, rect):
        self.marker = rect
        self.update()

    def snap(self):
        self.slide.stop()
        if self.target:
            self.set_marker(QRectF(self.target.geometry()))

    def select(self, button):
        if self.target is button:
            return
        self.target = button
        if animated(self) and self.marker.isValid():
            retarget(self.slide, self.marker, QRectF(button.geometry()))
        else:
            self.snap()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.snap()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#f0f4fa"))
        p.drawRoundedRect(self.rect(), 12, 12)
        p.setPen(QPen(QColor("#cedeFA"), 1))
        p.setBrush(QColor("#ffffff"))
        marker = self.marker if self.slide.state() == self.slide.State.Running else QRectF(self.target.geometry())
        p.drawRoundedRect(marker.adjusted(.5, .5, -.5, -.5), 8, 8)


class Reveal(QGraphicsEffect):
    """Move only painted content. Real controls remain in their final positions."""
    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget
        self.amount = 1.
        self.fade = tween(self, 190, self.step)
        self.fade.finished.connect(self.finish)
        widget.setGraphicsEffect(self)
        self.setEnabled(False)

    def step(self, value):
        self.amount = value
        self.update()

    def play(self):
        self.finish()
        if animated(self.widget):
            self.setEnabled(True)
            self.step(0.)
            retarget(self.fade, 0., 1.)

    def finish(self):
        self.fade.stop()
        self.setEnabled(False)

    def draw(self, painter):
        painter.save()
        painter.setOpacity(self.amount)
        painter.translate(0., (1.-self.amount)*6)
        self.drawSource(painter)
        painter.restore()


class StatusPainter(QStyledItemDelegate):
    """Animate the status dot only. The reported state and progress remain live."""
    colors = {"下载": "#1f5ae8", "完成": "#10845f", "失败": "#bf392f",
              "合并": "#7852bb", "转换": "#7852bb", "校验": "#7852bb"}

    def __init__(self, tree):
        super().__init__(tree)
        self.tree = tree
        self.transitions = {}

    def transition(self, item, before, after):
        uid = item.data(0, Qt.ItemDataRole.UserRole)
        color = self.colors.get(before, "#69768c")
        if uid in self.transitions:
            old = self.transitions.pop(uid)
            color = old.currentValue() or color
            old.stop()
            old.deleteLater()
        if not animated(self.tree):
            return
        anim = tween(self, 155, lambda _: self.tree.viewport().update())
        self.transitions[uid] = anim
        anim.finished.connect(lambda: self.transitions.pop(uid).deleteLater())
        retarget(anim, QColor(color), QColor(self.colors.get(after, "#69768c")))

    def finish(self):
        for anim in self.transitions.values():
            anim.stop()
            anim.deleteLater()
        self.transitions.clear()
        self.tree.viewport().update()

    def paint(self, p, option, index):
        state = index.data()
        anim = self.transitions.get(index.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole))
        color = anim.currentValue() if anim else QColor(self.colors.get(state, "#69768c"))
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPoint(option.rect.left()+7, option.rect.center().y()), 4, 4)
        p.setPen(QColor("#202b3b"))
        p.drawText(option.rect.adjusted(17, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, state)
        p.restore()


class Toggle(QPushButton):
    def __init__(self, label, checked=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(64, 44)
        self._value = float(checked)
        self.reduced = False
        self.animation = QPropertyAnimation(self, b"value", self)
        self.animation.setDuration(165)
        self.animation.setEasingCurve(curve())
        self.toggled.connect(self.move_knob)

    def get_value(self):
        return self._value

    def set_value(self, value):
        self._value = value
        self.update()

    value = Property(float, get_value, set_value)

    def move_knob(self, checked):
        self.animation.stop()
        if self.reduced or not animated(self):
            self.set_value(float(checked))
        else:
            self.animation.setStartValue(self._value)
            self.animation.setEndValue(float(checked))
            self.animation.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        off, on = QColor("#d9d7d5"), QColor("#1f5ae8")
        c = QColor(*[round(a + (b-a)*self._value) for a, b in zip(off.getRgb()[:3], on.getRgb()[:3])])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(0, 5, 64, 34, 17, 17)
        p.setBrush(QColor("white"))
        p.drawEllipse(QPoint(round(17 + self._value * 30), 22), 13, 13)
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#1f5ae8"), 2))
            p.drawRoundedRect(1, 2, 62, 40, 19, 19)


class MotionTabs(QWidget):
    """Live pages retain state; short, disposable snapshots provide cross-fades."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.reduced = False
        self.nav = QWidget()
        self.nav.setObjectName("nav")
        self.nav_layout = QHBoxLayout(self.nav)
        self.nav_layout.setContentsMargins(0, 0, 0, 4)
        self.nav_layout.setSpacing(24)
        self.buttons = []
        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        self.stack = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        self.underline = QFrame(self.nav)
        self.underline.setStyleSheet("background:#1f5ae8;border-radius:2px;")
        self.underline.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.line_animation = QPropertyAnimation(self.underline, b"geometry", self)
        self.line_animation.setDuration(190)
        self.line_animation.setEasingCurve(curve(True))
        self.overlays = []
        self.group = None
        self.nav.installEventFilter(self)

    def addTab(self, page, title):
        index = self.stack.addWidget(page)
        b = QPushButton(title)
        b.setObjectName("navTab")
        b.setCheckable(True)
        self.button_group.addButton(b)
        b.setChecked(index == 0)
        b.setMinimumHeight(44)
        b.clicked.connect(lambda: self.setCurrentIndex(index))
        b.installEventFilter(self)
        self.buttons.append(b)
        self.nav_layout.addWidget(b)
        QTimer.singleShot(0, self.reset_line)
        return index

    def currentIndex(self):
        return self.stack.currentIndex()

    def target_line(self):
        b = self.buttons[self.currentIndex()]
        return QRect(b.x(), self.nav.height()-4, b.width(), 4)

    def reset_line(self):
        if self.buttons:
            self.line_animation.stop()
            self.underline.setGeometry(self.target_line())
            self.underline.raise_()

    def eventFilter(self, obj, event):
        if obj is self.nav and event.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self.reset_line)
        if obj in self.buttons and event.type() == QEvent.Type.KeyPress:
            keys = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}
            key = event.key()
            if key in keys or key in (Qt.Key.Key_Home, Qt.Key.Key_End):
                i = (self.buttons.index(obj) + keys.get(key, 0)) % len(self.buttons)
                if key == Qt.Key.Key_Home:
                    i = 0
                if key == Qt.Key.Key_End:
                    i = len(self.buttons)-1
                self.setCurrentIndex(i)
                self.buttons[i].setFocus()
                return True
        return super().eventFilter(obj, event)

    def stop_transition(self):
        if self.group:
            self.group.stop()
            self.group.deleteLater()
            self.group = None
        for label in self.overlays:
            label.hide()
            label.deleteLater()
        self.overlays.clear()

    def setCurrentIndex(self, index):
        if index == self.currentIndex() or not 0 <= index < self.stack.count():
            return
        self.stop_transition()
        old = self.stack.currentWidget().grab() if animated(self) and not self.reduced else None
        self.stack.setCurrentIndex(index)
        for i, b in enumerate(self.buttons):
            b.setChecked(i == index)
        self.line_animation.stop()
        if self.reduced or not animated(self):
            self.reset_line()
            return
        self.line_animation.setStartValue(self.underline.geometry())
        self.line_animation.setEndValue(self.target_line())
        self.line_animation.start()
        # Fade out a single outgoing snapshot over a live, immediately interactive page.
        if old is None:
            return
        label = QLabel(self.stack)
        label.setPixmap(old)
        label.setGeometry(self.stack.rect())
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        effect = QGraphicsOpacityEffect(label)
        label.setGraphicsEffect(effect)
        effect.setOpacity(1.)
        label.show()
        self.overlays.append(label)
        self.group = QPropertyAnimation(effect, b"opacity", self)
        self.group.setDuration(150)
        self.group.setEasingCurve(curve())
        self.group.setStartValue(1.)
        self.group.setEndValue(0.)
        self.group.finished.connect(self.stop_transition)
        self.group.start()

    def resizeEvent(self, event):
        self.stop_transition()
        super().resizeEvent(event)


class Toast(QWidget):
    def __init__(self, parent, footer):
        super().__init__(parent)
        self.footer = footer
        self.avoid = None
        self.amount = 0.
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        footer.installEventFilter(self)
        self.reduced = False
        self._remaining = 1.0
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.label = QLabel(self)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setStyleSheet("color:white;background:transparent;font-size:14px;")
        self.group = QSequentialAnimationGroup(self)
        self.group.finished.connect(self.hide)
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)
        self.hide()

    def get_remaining(self):
        return self._remaining

    def set_remaining(self, value):
        self._remaining = value
        self.update()

    remaining = Property(float, get_remaining, set_remaining)

    def target_pos(self):
        point = QPoint(self.parentWidget().width()-self.width()-18, self.footer.y()-self.height()-12)
        if self.avoid is not None and self.avoid.isVisible():
            button = QRect(self.avoid.mapTo(self.parentWidget(), QPoint()), self.avoid.size())
            if button.intersects(QRect(point, self.size())):
                point.setY(78)
        return point

    def eventFilter(self, obj, event):
        if obj is self.footer and event.type() in (QEvent.Type.Move, QEvent.Type.Resize) and self.isVisible():
            self.move(self.target_pos() + QPoint(0, round(12*(1-self.amount))))
        return False

    def step(self, value):
        self.amount = value
        self.effect.setOpacity(value)
        self.move(self.target_pos() + QPoint(0, round(12*(1-value))))

    def settle(self):
        self.group.stop()
        self.step(1.)
        if self.isVisible():
            self.hide_timer.start(2200)

    def display(self, text):
        visible = self.isVisible()
        self.hide_timer.stop()
        self.group.stop()
        self.group.clear()
        self.label.setText(text)
        self.label.adjustSize()
        self.resize(min(460, max(178, self.label.width()+62)), 48)
        self.label.setGeometry(44, 0, self.width()-56, 46)
        self.set_remaining(1.)
        self.show()
        self.raise_()
        if self.reduced or not animated(self):
            self.settle()
            return
        self.step(self.amount if visible else 0.)
        if self.amount < 1:
            enter = tween(self.group, 220, self.step)
            enter.setStartValue(self.amount)
            enter.setEndValue(1.)
            self.group.addAnimation(enter)
        hold = QPropertyAnimation(self, b"remaining")
        hold.setDuration(2000)
        hold.setStartValue(1.)
        hold.setEndValue(0.)
        self.group.addAnimation(hold)
        leave = tween(self.group, 160, self.step)
        leave.setStartValue(1.)
        leave.setEndValue(0.)
        self.group.addAnimation(leave)
        self.group.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#172942"))
        p.drawRoundedRect(self.rect(), 11, 11)
        p.setBrush(QColor("#72dfbd"))
        p.drawEllipse(QPoint(24, 23), 9, 9)
        p.setPen(QPen(QColor("#172942"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(20, 23, 23, 26)
        p.drawLine(23, 26, 28, 20)
        if not self.reduced and self.group.state() == self.group.State.Running:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#77adff"))
            p.drawRoundedRect(11, self.height()-3, round((self.width()-22)*self._remaining), 3, 1, 1)
