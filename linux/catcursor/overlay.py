"""Multi-monitor transparent click-through overlay drawing the cat, hero powers, cursor dot, and yarn."""

from __future__ import annotations

import math
import random
import time
from typing import Optional

from PySide6.QtCore import QObject, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QRegion, QScreen
from PySide6.QtWidgets import QWidget

from .effects import draw_effects, qcolor_hex, with_toy_under
from .look import Look
from .follower import Follower, MouseSample
from .maths import V2, frac
from .model import Model
from .platform_linux import LayerShellHelper, PointerTracker, is_gnome, is_wayland, xwayland
from .pose import Act
from .powers import Powers
from .renderer import Renderer
from .rig import CANVAS_H, CANVAS_W, ORIGIN_X, ORIGIN_Y, build_rig
from .still import Sticker
from .style import Animal, Power
from .toys import Plaything


class YarnBall:
    """A ball of yarn living in virtual-desktop coordinates (Y-up)."""

    def __init__(self) -> None:
        self.present: bool = False
        self.x: float = 0.0
        self.y: float = 0.0
        self.vx: float = 0.0
        self.vy: float = 0.0
        self.spin: float = 0.0
        self.r: float = 17.0
        self._last_p: Optional[V2] = None

    @property
    def moving(self) -> bool:
        return self.present and math.hypot(self.vx, self.vy) > 3.0

    def toss(self, p: V2) -> None:
        self.present = True
        self.x, self.y = p.x, p.y
        self.vx = random.uniform(380.0, 620.0) * (1.0 if random.random() < 0.5 else -1.0)
        self.vy = random.uniform(-300.0, 300.0)
        self._last_p = V2(p.x, p.y)

    def remove(self) -> None:
        self.present = False
        self.vx = 0.0
        self.vy = 0.0

    def step(self, dt: float, p: V2, held: bool, bounds_x0: float, bounds_y0: float, bounds_w: float, bounds_h: float) -> None:
        if not self.present:
            return
        lp = self._last_p if self._last_p is not None else p
        self._last_p = V2(p.x, p.y)
        pvx = (p.x - lp.x) / max(dt, 0.001)
        pvy = (p.y - lp.y) / max(dt, 0.001)

        ox = self.x - p.x
        oy = self.y - p.y
        dd = math.hypot(ox, oy)
        sp = math.hypot(pvx, pvy)
        if dd < self.r + 8.0 and sp > 280.0:
            n = max(dd, 1.0)
            push = min(750.0, sp * 0.5)
            self.vx = ox / n * push * 0.4 + pvx / max(sp, 1.0) * push
            self.vy = oy / n * push * 0.4 + pvy / max(sp, 1.0) * push

        self.x += self.vx * dt
        self.y += self.vy * dt
        self.spin -= self.vx * dt / self.r
        f = math.exp(-1.5 * dt)
        self.vx *= f
        self.vy *= f
        if math.hypot(self.vx, self.vy) < 3.0:
            self.vx = 0.0
            self.vy = 0.0

        r = self.r
        min_x, max_x = bounds_x0 + r, bounds_x0 + bounds_w - r
        min_y, max_y = bounds_y0 + r, bounds_y0 + bounds_h - r
        if self.x < min_x:
            self.x = min_x
            self.vx = abs(self.vx) * 0.7
        elif self.x > max_x:
            self.x = max_x
            self.vx = -abs(self.vx) * 0.7
        if self.y < min_y:
            self.y = min_y
            self.vy = abs(self.vy) * 0.7
        elif self.y > max_y:
            self.y = max_y
            self.vy = -abs(self.vy) * 0.7

    def draw(self, painter: QPainter, cx: float, cy: float) -> None:
        if not self.present:
            return
        r = 16.0
        gold = qcolor_hex(Look.now.accent)
        dark = qcolor_hex(Look.now.dark)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(cx - 32.0, cy - 32.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 36))
        painter.drawEllipse(QRectF(20.0, 42.0, 34.0, 11.0))

        tail = QPainterPath(QPointF(38.0, 46.0))
        tail.cubicTo(QPointF(48.0, 56.0), QPointF(52.0, 42.0), QPointF(61.0, 49.0))
        painter.setPen(QPen(QColor(255, 255, 255), 4.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(tail)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255))
        painter.drawEllipse(QRectF(32.0 - r - 1.8, 32.0 - r - 1.8, 2.0 * r + 3.6, 2.0 * r + 3.6))

        painter.setPen(QPen(gold, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(tail)

        painter.translate(32.0, 32.0)
        painter.rotate(math.degrees(-self.spin))
        clip = QPainterPath()
        clip.addEllipse(QRectF(-r, -r, 2.0 * r, 2.0 * r))
        painter.setClipPath(clip)
        painter.fillPath(clip, gold)
        painter.setPen(QPen(dark, 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for ang, cnt in ((0.5, 5), (-1.0, 4), (2.2, 4)):
            painter.save()
            painter.rotate(math.degrees(ang))
            for i in range(cnt):
                y = 3.0 + i * 3.2
                q = QPainterPath(QPointF(-r, y - 5.0))
                q.quadTo(QPointF(0.0, y + 7.0), QPointF(r * 0.7, y - 3.0))
                painter.drawPath(q)
            painter.restore()
        painter.restore()


class OverlaySurface(QWidget):
    """One per-monitor transparent click-through overlay surface using dirty-rect repaints."""

    def __init__(self, screen: QScreen) -> None:
        super().__init__(None)
        self.target_screen = screen
        self._char_img: Optional[QImage] = None
        self._char_rect = QRectF()
        self._spark_img: Optional[QImage] = None
        self._spark_rect = QRectF()
        self._yarn: Optional[YarnBall] = None
        self._yarn_pos: Optional[QPointF] = None
        self._dot_pos: Optional[QPointF] = None
        self.pointer: Optional[tuple[QImage, bool]] = None  # own pointer picture and whether it clicks with its tip (X11)
        self._opacity: float = 1.0
        self._prev_dirty = QRect()

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        on_xwayland = xwayland()
        if on_xwayland:
            # GNOME has no layer-shell: an X11 window the window manager leaves alone stays on top,
            # lets clicks through and stays out of Alt+Tab.
            flags |= Qt.WindowType.X11BypassWindowManagerHint
        self.setWindowFlags(flags)
        self.setWindowTitle("Cat Cursor Overlay")

        # Mutter treats a monitor-sized override-redirect window as fullscreen
        # and hides the top bar. Leave one logical pixel free at the bottom.
        self._bottom_inset = 1 if on_xwayland and is_gnome() else 0
        self.sync_geometry()
        self.winId()
        if is_wayland():
            LayerShellHelper.configure_overlay(self.windowHandle(), screen)
            self.setMask(QRegion())

    def sync_geometry(self) -> QRect:
        g = self.target_screen.geometry().adjusted(0, 0, 0, -self._bottom_inset)
        if self.geometry() != g:
            self.setGeometry(g)
        return g

    def present(
        self,
        char_img: Optional[QImage],
        char_rect: QRectF,
        spark_img: Optional[QImage],
        spark_rect: QRectF,
        yarn: Optional[YarnBall],
        yarn_pos: Optional[QPointF],
        dot_pos: Optional[QPointF],
        opacity: float,
    ) -> None:
        self._char_img = char_img
        self._char_rect = char_rect
        self._spark_img = spark_img
        self._spark_rect = spark_rect
        self._yarn = yarn
        self._yarn_pos = yarn_pos
        self._dot_pos = dot_pos
        self._opacity = opacity

        bounds = QRect(0, 0, self.width(), self.height())
        cur = QRect()
        if char_img is not None and not char_rect.isEmpty():
            r = char_rect.toAlignedRect().adjusted(-4, -4, 4, 4)
            if r.intersects(bounds):
                cur = cur.united(r)
        if spark_img is not None and not spark_rect.isEmpty():
            r = spark_rect.toAlignedRect().adjusted(-4, -4, 4, 4)
            if r.intersects(bounds):
                cur = cur.united(r)
        if yarn is not None and yarn.present and yarn_pos is not None:
            r = QRect(int(yarn_pos.x()) - 40, int(yarn_pos.y()) - 40, 80, 80)
            if r.intersects(bounds):
                cur = cur.united(r)
        if dot_pos is not None:
            n = 36 if self.pointer is not None else 12
            r = QRect(int(dot_pos.x()) - n, int(dot_pos.y()) - n, 2 * n, 2 * n)
            if r.intersects(bounds):
                cur = cur.united(r)

        dirty = cur.united(self._prev_dirty).intersected(bounds)
        self._prev_dirty = cur.intersected(bounds)
        if not dirty.isEmpty():
            self.update(dirty)

    def paintEvent(self, event) -> None:
        if self._opacity <= 0.005:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setOpacity(self._opacity)

        if self._spark_img is not None and not self._spark_rect.isEmpty():
            painter.drawImage(self._spark_rect, self._spark_img)

        if self._yarn is not None and self._yarn.present and self._yarn_pos is not None:
            self._yarn.draw(painter, self._yarn_pos.x(), self._yarn_pos.y())

        if self._char_img is not None and not self._char_rect.isEmpty():
            painter.drawImage(self._char_rect.topLeft(), self._char_img)

        if self._dot_pos is not None and self.pointer is not None:
            img, tip = self.pointer
            side = 32.0
            at = self._dot_pos if tip else self._dot_pos - QPointF(side / 2.0, side / 2.0)
            painter.drawImage(QRectF(at.x(), at.y(), side, side), img)
        elif self._dot_pos is not None:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(QPen(QColor(255, 255, 255), 1.5))
            painter.setBrush(QColor(64, 64, 64, 240))
            painter.drawEllipse(self._dot_pos, 4.5, 4.5)

        painter.end()


class OverlayWindow(QObject):
    """Multi-monitor overlay controller managing one OverlaySurface per QScreen."""

    def __init__(self, model: Model) -> None:
        super().__init__(None)
        self.model = model
        self.follower = Follower()
        self.powers = Powers()
        self.yarn = YarnBall()
        self.tracker = PointerTracker(on_toggle=lambda: self.model.toggle(not self.model.set.enabled))

        self._running = False
        self._last_t = 0.0
        self._last_mouse = MouseSample()
        self._surfaces: dict[QScreen, OverlaySurface] = {}
        self._typing_hidden = False
        self._fade = 1.0

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)

        self.model.settings_changed.connect(self._wake_soon)
        self.model.changed.connect(self._wake_soon)

        gui = QGuiApplication.instance()
        if gui is not None:
            gui.screenAdded.connect(self._on_screen_added)
            gui.screenRemoved.connect(self._on_screen_removed)

    @property
    def running(self) -> bool:
        return self._running

    def _own_pointer(self) -> Optional[tuple[QImage, bool]]:
        """On X11 the overlay draws the dot, so it draws the user's own pointer picture too."""
        st = self.model.set
        key = (st.pointer_image, st.pointer_tip)
        if getattr(self, "_pointer_key", None) != key:
            from .cursor_hide import load_pointer_picture

            img = load_pointer_picture(st.pointer_image)
            if img is not None:
                img = img.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._pointer_key, self._pointer = key, (None if img is None else (img, st.pointer_tip))
        return self._pointer

    def _wake_soon(self) -> None:
        if self._running:
            if self._timer.interval() > 16:
                self._timer.setInterval(16)
            if self.tracker.can_hide_cursor:
                self.tracker.set_cursor_mode(self.model.set.hide_pointer, self.model.set.show_dot, self.model.set.pointer_image, self.model.set.pointer_tip)

    def _virtual_bounds(self) -> tuple[float, float, float, float]:
        screens = QGuiApplication.screens()
        if not screens:
            return (0.0, 0.0, 1920.0, 1080.0)
        r = QRect()
        for sc in screens:
            r = r.united(sc.geometry())
        return (float(r.x()), float(r.y()), float(r.width()), float(r.height()))

    def _on_screen_added(self, screen: QScreen) -> None:
        if self._running and screen not in self._surfaces:
            surf = OverlaySurface(screen)
            surf.show()
            self._surfaces[screen] = surf

    def _on_screen_removed(self, screen: QScreen) -> None:
        surf = self._surfaces.pop(screen, None)
        if surf is not None:
            surf.hide()
            surf.deleteLater()

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        vx, vy, vw, vh = self._virtual_bounds()

        for sc in QGuiApplication.screens():
            if sc not in self._surfaces:
                surf = OverlaySurface(sc)
                surf.show()
                self._surfaces[sc] = surf

        self.tracker.start(vh)
        if self.tracker.can_hide_cursor:
            self.tracker.set_cursor_mode(self.model.set.hide_pointer, self.model.set.show_dot, self.model.set.pointer_image, self.model.set.pointer_tip)

        m = self.tracker.sample(vx, vy, vw, vh)
        self.follower.jump(V2(m.p.x + 60.0, m.p.y + 30.0))
        self._last_t = time.monotonic()
        self._typing_hidden = False
        self._fade = 1.0
        self._timer.start(16)

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._timer.stop()
        self.tracker.stop()
        self.powers.clear()
        self.yarn.remove()
        for surf in list(self._surfaces.values()):
            surf.hide()
            surf.deleteLater()
        self._surfaces.clear()

    def toggle_yarn(self) -> None:
        if self.yarn.present:
            self.yarn.remove()
        else:
            self.yarn.toss(self._last_mouse.p)
            self._wake_soon()

    def _tick(self) -> None:
        if not self._running:
            return
        now = time.monotonic()
        dt = max(0.001, min(0.05, now - self._last_t))
        self._last_t = now

        vx, vy, vw, vh = self._virtual_bounds()
        m = self.tracker.sample(vx, vy, vw, vh)
        m.typed = self.tracker.poll_typing_pulse(self.follower.idle)
        self._last_mouse = m

        k = self.model.set.size / 100.0
        self.follower.size = k
        self.follower.allow_sleep = self.model.set.naps
        self.follower.toy = Plaything.read(self.model.set.toy)
        was_x, was_y = self.follower.pos.x, self.follower.pos.y
        self.follower.step(dt, m)
        if self.follower.cue is not None:
            self.model.sound(self.follower.cue)

        # Step aside while typing (privacy-safe idle reset detection)
        if not self.model.set.hide_typing:
            self._typing_hidden = False
        elif m.typed:
            self._typing_hidden = True
        if self.follower.idle < 0.05 or (self.follower.calm > 30.0 and self.follower.anim.act is Act.PLAY):
            self._typing_hidden = False  # the typing is long over: come back and play
        target_fade = 0.0 if self._typing_hidden else 1.0
        self._fade += (target_fade - self._fade) * (1.0 - math.exp(-10.0 * dt))
        alpha = self._fade * self.model.set.opacity

        s = self.model.current
        a = self.follower.anim
        q = k * self.follower.shrink

        # Step superhero powers in virtual-desktop Y-up space
        paw_world = V2(
            self.follower.pos.x + math.cos(a.heading) * 33.0 * q,
            self.follower.pos.y + math.sin(a.heading) * 33.0 * 0.42 * q,
        )
        self.powers.step(
            dt,
            Power.NONE if s.animal is Animal.PICTURE else s.power,
            s, self.follower.pos, q, a.act, self.follower.cue, paw_world,
            quiet=(alpha < 0.5),
        )

        # Step yarn in virtual-desktop Y-up space (0..vw, 0..vh)
        self.yarn.step(dt, m.p, m.left, 0.0, 0.0, vw, vh)

        # Render character ONCE per frame (shared across all monitors it overlaps!)
        # Use 1.25x oversampling on HiDPI (capped at 1.5x) for crispness + high FPS
        char_img: Optional[QImage] = None
        disp_w = CANVAS_W * q
        disp_h = CANVAS_H * q
        # Global top-left of character canvas in Qt virtual desktop coords (Y-down):
        # Virtual local Y-up y_up maps to Qt global Y-down: gy = vy + (vh - y_up)
        cat_gx = vx + (self.follower.pos.x - ORIGIN_X * q)
        cat_gy = vy + (vh - (self.follower.pos.y - ORIGIN_Y * q)) - disp_h

        if alpha > 0.01:
            dpr = 1.0
            for sc in self._surfaces:
                dpr = max(dpr, min(1.5, sc.devicePixelRatio()))
            cw = max(8, int(round(disp_w * dpr)))
            ch = max(8, int(round(disp_h * dpr)))
            if s.animal is Animal.PICTURE:
                char_img = QImage(cw, ch, QImage.Format.Format_ARGB32_Premultiplied)
                char_img.fill(Qt.GlobalColor.transparent)
                p = QPainter(char_img)
                Sticker.draw_live(p, a, s, q * dpr, h_px=float(ch))
                p.end()
            else:
                rf = build_rig(
                    a.pose, s,
                    heading=a.heading + a.spin,
                    eyes=a.eyes,
                    spinner=frac(a.time) if a.act is Act.LOADING else -1.0,
                    time=a.time,
                    wind=a.wind,
                )
                char_img = Renderer.shared().render_character(rf, cw, ch, q * dpr)
                char_img = with_toy_under(char_img, a, q * dpr, canvas_h_px=float(ch))
                p = QPainter(char_img)
                draw_effects(p, a, rf, s, q * dpr, canvas_h_px=float(ch), bones=False)
                p.end()
            char_img.setDevicePixelRatio(dpr)

        # Render sparks only inside the tight bounding box around active sparks
        sparks = [] if self.powers.empty else self.powers.sparks(s, q)
        spark_img: Optional[QImage] = None
        spark_gx = spark_gy = spark_gw = spark_gh = 0.0
        if sparks and alpha > 0.01:
            min_sx, min_sy, max_sx, max_sy = 1e9, 1e9, -1e9, -1e9
            for i in range(0, len(sparks), 12):
                ax, ay, bx, by = sparks[i], sparks[i + 1], sparks[i + 2], sparks[i + 3]
                r = max(sparks[i + 8], sparks[i + 9]) * 4.0 + 12.0
                min_sx = min(min_sx, ax - r, bx - r)
                max_sx = max(max_sx, ax + r, bx + r)
                min_sy = min(min_sy, ay - r, by - r)
                max_sy = max(max_sy, ay + r, by + r)
            min_sx = max(0.0, min_sx)
            min_sy = max(0.0, min_sy)
            max_sx = min(vw, max_sx)
            max_sy = min(vh, max_sy)
            bw = max_sx - min_sx
            bh = max_sy - min_sy
            if bw > 2.0 and bh > 2.0:
                sp_scale = 0.6
                sw_px = max(2, int(round(bw * sp_scale)))
                sh_px = max(2, int(round(bh * sp_scale)))
                spark_img = Renderer.shared().render_sparks(sparks, min_sx, min_sy, bw, bh, sw_px, sh_px)
                spark_gx = vx + min_sx
                spark_gy = vy + (vh - max_sy)
                spark_gw = bw
                spark_gh = bh

        # Global yarn & software dot coordinates (Y-down)
        yarn_gx = vx + self.yarn.x
        yarn_gy = vy + (vh - self.yarn.y)
        show_sw_dot = self.model.set.show_dot and self.tracker.uses_software_dot and self.model.set.hide_pointer and not self._typing_hidden
        dot_gx = vx + m.p.x
        dot_gy = vy + (vh - m.p.y)

        # Present onto every monitor surface (dirty-rect only, zero work on idle monitors!)
        for surf in list(self._surfaces.values()):
            sg = surf.sync_geometry()
            sx, sy = float(sg.x()), float(sg.y())
            local_char_rect = QRectF(cat_gx - sx, cat_gy - sy, disp_w, disp_h)
            local_spark_rect = QRectF(spark_gx - sx, spark_gy - sy, spark_gw, spark_gh) if spark_img is not None else QRectF()
            local_yarn = QPointF(yarn_gx - sx, yarn_gy - sy) if self.yarn.present else None
            local_dot = QPointF(dot_gx - sx, dot_gy - sy) if show_sw_dot else None
            surf.pointer = self._own_pointer() if show_sw_dot else None
            surf.present(char_img, local_char_rect, spark_img, local_spark_rect, self.yarn, local_yarn, local_dot, alpha)

        # Adaptive frame pacing
        quiet = (
            self.follower.idle > 1.5
            and math.hypot(self.follower.pos.x - was_x, self.follower.pos.y - was_y) < 0.05
            and not self.yarn.moving
            and self.powers.empty
            and a.act is not Act.PLAY
            and a.toy_show < 0.02
            and abs(self._fade - target_fade) < 0.01
        )
        want_ms = 66 if (a.act is Act.SLEEP and self.follower.idle > 45.0) else (33 if quiet else 16)
        if self._timer.interval() != want_ms:
            self._timer.setInterval(want_ms)
