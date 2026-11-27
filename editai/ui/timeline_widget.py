"""Timeline view: tracks, clips, ruler, playhead. Emits edit *requests*;
the editor applies them through EditSession (so every change is undoable)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QScrollArea, QSizePolicy, QWidget

from editai.timeline.model import Clip, Timeline
from editai.ui import theme

RULER_H = 24
TRACK_H = 46
HEADER_W = 104
EDGE_PX = 6
SNAP_PX = 8

ROLE_LABEL = {"mic": "マイク", "discord": "Discord", "game": "ゲーム", "other": "その他"}


def fmt_ruler(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    return f"{m}:{s:02d}"


class TimelineCanvas(QWidget):
    seek_requested = Signal(float)
    move_requested = Signal(list, float, object)   # clip ids, delta seconds, target track id|None
    trim_requested = Signal(str, str, float)       # clip id, 'start'|'end', new time
    selection_changed = Signal(list)
    track_toggle_requested = Signal(str, str)      # track id, 'muted'|'locked'
    zoom_changed = Signal(float)

    def __init__(self):
        super().__init__()
        self.timeline = Timeline()
        self.media_names: dict[int, str] = {}
        self.pps = 40.0          # pixels per second
        self.playhead = 0.0
        self.mark_in: float | None = None
        self.mark_out: float | None = None
        self.selected: list[str] = []
        self.markers: list[tuple[float, float, str]] = []  # (t0, t1, color) e.g. cut candidates
        self._drag: dict | None = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    # ------------------------------------------------------------ geometry
    def x_of(self, t: float) -> float:
        return HEADER_W + t * self.pps

    def t_of(self, x: float) -> float:
        return max(0.0, (x - HEADER_W) / self.pps)

    def track_y(self, index: int) -> int:
        return RULER_H + index * TRACK_H

    def track_index_at(self, y: float) -> int | None:
        if y < RULER_H:
            return None
        i = int((y - RULER_H) // TRACK_H)
        return i if i < len(self.timeline.tracks) else None

    def clip_rect(self, c: Clip) -> QRectF:
        idx = next(i for i, t in enumerate(self.timeline.tracks) if t.id == c.track_id)
        return QRectF(self.x_of(c.start), self.track_y(idx) + 3,
                      max(2.0, c.duration * self.pps), TRACK_H - 6)

    def sizeHint(self) -> QSize:
        w = int(HEADER_W + (self.timeline.duration + 30) * self.pps)
        h = RULER_H + max(1, len(self.timeline.tracks)) * TRACK_H + 8
        return QSize(max(w, 600), h)

    def set_timeline(self, tl: Timeline, media_names: dict[int, str]) -> None:
        self.timeline = tl
        self.media_names = media_names
        ids = {c.id for c in tl.clips}
        self.selected = [i for i in self.selected if i in ids]
        self.resize(self.sizeHint())
        self.update()

    def set_zoom(self, pps: float) -> None:
        self.pps = min(800.0, max(0.5, pps))
        self.resize(self.sizeHint())
        self.update()
        self.zoom_changed.emit(self.pps)

    def set_playhead(self, t: float) -> None:
        self.playhead = max(0.0, t)
        self.update()

    def _visible_left(self) -> int:
        return self.visibleRegion().boundingRect().left()

    # -------------------------------------------------------------- paint
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.BG))
        tl = self.timeline
        # tracks
        for i, tr in enumerate(tl.tracks):
            y = self.track_y(i)
            p.fillRect(QRectF(0, y, self.width(), TRACK_H),
                       QColor(theme.PANEL if i % 2 == 0 else theme.BG))
        # range marks / markers
        for t0, t1, color in self.markers:
            p.fillRect(QRectF(self.x_of(t0), RULER_H, (t1 - t0) * self.pps, self.height()),
                       QColor(color))
        if self.mark_in is not None and self.mark_out is not None and self.mark_out > self.mark_in:
            c = QColor(theme.ACCENT)
            c.setAlpha(40)
            p.fillRect(QRectF(self.x_of(self.mark_in), 0,
                              (self.mark_out - self.mark_in) * self.pps, self.height()), c)
        # clips
        font = QFont(self.font())
        font.setPointSize(8)
        p.setFont(font)
        drag_ids, drag_dx = set(), 0.0
        if self._drag and self._drag["mode"] == "move" and self._drag.get("moved"):
            drag_ids = set(self._drag["ids"])
            drag_dx = self._drag["delta"] * self.pps
        for c in tl.clips:
            tr = tl.track(c.track_id)
            r = self.clip_rect(c)
            if c.id in drag_ids:
                r.translate(drag_dx, 0)
            base = QColor("#2b6f8a" if tr.kind == "video" else "#2f7a55")
            if not c.enabled or tr.muted:
                base = QColor("#3a3f48")
            p.setBrush(base)
            pen = QPen(QColor(theme.ACCENT) if c.id in self.selected else QColor("#0b0d10"))
            pen.setWidthF(2 if c.id in self.selected else 1)
            p.setPen(pen)
            p.drawRoundedRect(r, 3, 3)
            # fades
            if c.fade_in > 0 or c.fade_out > 0:
                p.setPen(QPen(QColor(255, 255, 255, 120), 1))
                if c.fade_in > 0:
                    p.drawLine(QPointF(r.left(), r.bottom()),
                               QPointF(r.left() + c.fade_in * self.pps, r.top()))
                if c.fade_out > 0:
                    p.drawLine(QPointF(r.right() - c.fade_out * self.pps, r.top()),
                               QPointF(r.right(), r.bottom()))
            if r.width() > 24:
                p.setPen(QColor(theme.TEXT))
                name = c.label or self.media_names.get(c.media_id, f"#{c.media_id}")
                if c.audio_stream is not None:
                    name += f"  [音声{c.audio_stream + 1}]"
                if c.group_id:
                    name = "🔗 " + name
                p.drawText(r.adjusted(5, 2, -4, -2),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, name)
        # ruler
        left = self._visible_left()
        p.fillRect(QRectF(0, 0, self.width(), RULER_H), QColor(theme.PANEL_ALT))
        step = self._ruler_step()
        p.setPen(QColor(theme.TEXT_DIM))
        t = 0.0
        end_t = self.t_of(self.width())
        while t <= end_t:
            x = self.x_of(t)
            p.drawLine(QPointF(x, RULER_H - 6), QPointF(x, RULER_H))
            p.drawText(QPointF(x + 3, RULER_H - 9), fmt_ruler(t))
            t += step
        # headers (stick to the visible left edge)
        for i, tr in enumerate(tl.tracks):
            y = self.track_y(i)
            hr = QRectF(left, y, HEADER_W, TRACK_H)
            p.fillRect(hr, QColor(theme.PANEL_ALT))
            p.setPen(QColor(theme.BORDER))
            p.drawLine(QPointF(left + HEADER_W, y), QPointF(left + HEADER_W, y + TRACK_H))
            p.setPen(QColor(theme.TEXT))
            label = tr.name + (f" {ROLE_LABEL[tr.role]}" if tr.role in ROLE_LABEL else "")
            p.drawText(hr.adjusted(6, 4, -4, -24), Qt.AlignmentFlag.AlignLeft, label)
            for j, (key, on) in enumerate((("muted", tr.muted), ("locked", tr.locked))):
                br = self._toggle_rect(i, j)
                p.setPen(QColor(theme.BORDER))
                p.setBrush(QColor(theme.WARN if on else theme.BG))
                p.drawRect(br)
                p.setPen(QColor("#001218" if on else theme.TEXT_DIM))
                text = ("M" if tr.kind == "audio" else "H") if key == "muted" else "L"
                p.drawText(br, Qt.AlignmentFlag.AlignCenter, text)
        p.fillRect(QRectF(left, 0, HEADER_W, RULER_H), QColor(theme.PANEL_ALT))
        # playhead
        x = self.x_of(self.playhead)
        p.setPen(QPen(QColor(theme.DANGER), 1.5))
        p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        p.end()

    def _toggle_rect(self, track_index: int, j: int) -> QRectF:
        left = self._visible_left()
        y = self.track_y(track_index)
        return QRectF(left + 6 + j * 24, y + TRACK_H - 22, 20, 16)

    def _ruler_step(self) -> float:
        for s in (0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800):
            if s * self.pps >= 70:
                return s
        return 3600

    # -------------------------------------------------------------- mouse
    def _hit_clip(self, pos: QPointF) -> tuple[Clip | None, str | None]:
        for c in reversed(self.timeline.clips):
            r = self.clip_rect(c)
            if r.contains(pos):
                if pos.x() - r.left() <= EDGE_PX and r.width() > 3 * EDGE_PX:
                    return c, "start"
                if r.right() - pos.x() <= EDGE_PX and r.width() > 3 * EDGE_PX:
                    return c, "end"
                return c, None
        return None, None

    def _snap(self, t: float, exclude: set[str]) -> float:
        best, best_d = t, SNAP_PX / self.pps
        pts = [self.playhead] + [x for c in self.timeline.clips if c.id not in exclude
                                 for x in (c.start, c.end)]
        for s in pts:
            if abs(s - t) < best_d:
                best, best_d = s, abs(s - t)
        return best

    def mousePressEvent(self, e) -> None:
        pos = e.position()
        if e.button() != Qt.MouseButton.LeftButton:
            return
        left = self._visible_left()
        if pos.x() < left + HEADER_W:
            idx = self.track_index_at(pos.y())
            if idx is not None:
                for j, key in enumerate(("muted", "locked")):
                    if self._toggle_rect(idx, j).contains(pos):
                        self.track_toggle_requested.emit(self.timeline.tracks[idx].id, key)
            return
        if pos.y() < RULER_H:
            self._drag = {"mode": "seek"}
            self.seek_requested.emit(self.t_of(pos.x()))
            return
        clip, edge = self._hit_clip(pos)
        if clip is None:
            if not (e.modifiers() & (Qt.KeyboardModifier.ControlModifier |
                                     Qt.KeyboardModifier.ShiftModifier)):
                self.selected = []
                self.selection_changed.emit([])
            self._drag = {"mode": "seek"}
            self.seek_requested.emit(self.t_of(pos.x()))
            self.update()
            return
        if e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            if clip.id in self.selected:
                self.selected.remove(clip.id)
            else:
                self.selected.append(clip.id)
        elif clip.id not in self.selected:
            self.selected = [clip.id]
        self.selection_changed.emit(list(self.selected))
        if edge:
            self._drag = {"mode": "trim", "clip": clip.id, "edge": edge, "x0": pos.x(),
                          "t": clip.start if edge == "start" else clip.end}
        else:
            ids = [c.id for c in self.timeline.group_members(self.selected)]
            self._drag = {"mode": "move", "ids": ids, "x0": pos.x(), "y0": pos.y(), "delta": 0.0,
                          "moved": False, "anchor": clip.start, "anchor_id": clip.id}
        self.update()

    def mouseMoveEvent(self, e) -> None:
        pos = e.position()
        if self._drag is None:
            clip, edge = self._hit_clip(pos)
            self.setCursor(Qt.CursorShape.SizeHorCursor if edge else Qt.CursorShape.ArrowCursor)
            return
        mode = self._drag["mode"]
        if mode == "seek":
            self.seek_requested.emit(self.t_of(pos.x()))
        elif mode == "move":
            dx = pos.x() - self._drag["x0"]
            if abs(dx) > 3 or self._drag["moved"]:
                self._drag["moved"] = True
                ids = set(self._drag["ids"])
                anchor_c = self.timeline.clip(self._drag["anchor_id"])
                new_start = self._snap(max(0.0, self._drag["anchor"] + dx / self.pps), ids)
                new_end = self._snap(new_start + anchor_c.duration, ids)
                if new_end != new_start + anchor_c.duration:
                    new_start = new_end - anchor_c.duration
                self._drag["delta"] = new_start - self._drag["anchor"]
                self.update()
        elif mode == "trim":
            t = self._snap(self.t_of(pos.x()), {self._drag["clip"]})
            self._drag["t"] = t
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        d, self._drag = self._drag, None
        if not d:
            return
        if d["mode"] == "move" and d["moved"]:
            target = None
            idx = self.track_index_at(e.position().y())
            anchor = self.timeline.clip(d["anchor_id"])
            if idx is not None and self.timeline.tracks[idx].id != anchor.track_id and len(d["ids"]) == 1:
                target = self.timeline.tracks[idx].id
            self.move_requested.emit(d["ids"], d["delta"], target)
        elif d["mode"] == "trim":
            self.trim_requested.emit(d["clip"], d["edge"], d["t"])
        self.update()

    def wheelEvent(self, e) -> None:
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.25 if e.angleDelta().y() > 0 else 0.8
            self.set_zoom(self.pps * factor)
            e.accept()
        else:
            e.ignore()


class TimelineView(QScrollArea):
    def __init__(self):
        super().__init__()
        self.canvas = TimelineCanvas()
        self.setWidget(self.canvas)
        self.setWidgetResizable(False)
        self.setMinimumHeight(140)
        self.horizontalScrollBar().valueChanged.connect(lambda _v: self.canvas.update())

    def ensure_playhead_visible(self) -> None:
        x = int(self.canvas.x_of(self.canvas.playhead))
        self.ensureVisible(x, 0, 80, 0)
