"""Componentes visuais reutilizáveis do Tubee Player (PySide6)."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from themes import MEDIA_TYPE_LABELS, fmt_duration_short, fmt_size


class FlowLayout(QLayout):
    """Layout com quebra de linha automática para chips, tags e badges."""

    def __init__(self, parent=None, margin: int = 0, h_spacing: int = 6, v_spacing: int = 6):
        super().__init__(parent)
        self.setContentsMargins(margin, margin, margin, margin)
        self._h_space = h_spacing
        self._v_space = v_spacing
        self._items = []

    def addItem(self, item):
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def clear(self) -> None:
        while self._items:
            item = self._items.pop(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = eff.x()
        y = eff.y()
        line_h = 0

        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden() and not test_only:
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_space
            if next_x - self._h_space > eff.right() and line_h > 0:
                x = eff.x()
                y = y + line_h + self._v_space
                next_x = x + hint.width() + self._h_space
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_h = max(line_h, hint.height())

        return y + line_h - rect.y() + m.bottom()


class FlowContainer(QWidget):
    """Widget wrapper para FlowLayout que informa altura real ao layout pai."""

    def __init__(self, h_spacing: int = 7, v_spacing: int = 6, parent=None):
        super().__init__(parent)
        self.flow = FlowLayout(self, margin=0, h_spacing=h_spacing, v_spacing=v_spacing)
        sp = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    def add_widget(self, w: QWidget) -> None:
        self.flow.addWidget(w)
        self._sync_height()

    def clear(self) -> None:
        self.flow.clear()
        self._sync_height()

    def _sync_height(self) -> None:
        w = max(self.width(), 220)
        h = self.flow.heightForWidth(w) if self.flow.count() > 0 else 0
        self.setMinimumHeight(max(0, h))
        self.updateGeometry()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self.flow.heightForWidth(max(width, 120)) if self.flow.count() > 0 else 0

    def sizeHint(self) -> QSize:
        w = max(self.width(), 320)
        return QSize(w, self.heightForWidth(w))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_height()


class RoundedImageWidget(QWidget):
    """Exibe QPixmap com recorte suave arredondado, aspect-cover e badges opcionais."""

    def __init__(
        self,
        placeholder: str = "",
        radius: int = 10,
        top_only: bool = False,
        bg_color: str = "#131416",
        parent=None,
    ):
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._scaled: QPixmap | None = None
        self._scaled_size = QSize()
        self._placeholder = placeholder
        self._radius = radius
        self._top_only = top_only
        self._bg_color = QColor(bg_color)
        self._badges: dict[str, tuple[str, QColor | None, QColor | None]] = {}

    def set_pixmap_bytes(self, data: bytes) -> bool:
        pix = QPixmap()
        if pix.loadFromData(data):
            self.set_pixmap(pix)
            return True
        return False

    def set_pixmap(self, pix: QPixmap | None) -> None:
        self._pixmap = pix
        self._scaled = None
        self._scaled_size = QSize()
        self.update()

    def pixmap(self) -> QPixmap | None:
        return self._pixmap

    def set_badge(
        self,
        corner: str,
        text: str,
        bg: str = "#cc0d1117",
        fg: str = "#f0f3f8",
    ) -> None:
        """corner: 'tl' | 'tr' | 'bl' | 'br'."""
        if not text:
            self._badges.pop(corner, None)
        else:
            self._badges[corner] = (text, QColor(bg) if bg else None, QColor(fg) if fg else None)
        self.update()

    def _clip_path(self, rect: QRectF) -> QPainterPath:
        path = QPainterPath()
        r = float(self._radius)
        if r <= 0:
            path.addRect(rect)
            return path
        if not self._top_only:
            path.addRoundedRect(rect, r, r)
            return path
        x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
        path.moveTo(x + r, y)
        path.lineTo(x + w - r, y)
        path.quadTo(x + w, y, x + w, y + r)
        path.lineTo(x + w, y + h)
        path.lineTo(x, y + h)
        path.lineTo(x, y + r)
        path.quadTo(x, y, x + r, y)
        path.closeSubpath()
        return path

    def _ensure_scaled(self, target: QSize) -> QPixmap | None:
        if self._pixmap is None or self._pixmap.isNull() or target.isEmpty():
            return None
        if self._scaled is None or self._scaled_size != target:
            scaled = self._pixmap.scaled(
                target,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = max(0, (scaled.width() - target.width()) // 2)
            sy = max(0, (scaled.height() - target.height()) // 2)
            self._scaled = scaled.copy(sx, sy, target.width(), target.height())
            self._scaled_size = QSize(target)
        return self._scaled

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = QRectF(self.rect())
        path = self._clip_path(rect)
        painter.setClipPath(path)
        painter.fillRect(rect, self._bg_color)

        scaled = self._ensure_scaled(self.size())
        if scaled is not None:
            painter.drawPixmap(0, 0, scaled)
            if "bl" in self._badges or "br" in self._badges:
                grad = QLinearGradient(0, rect.height() * 0.55, 0, rect.height())
                grad.setColorAt(0.0, QColor(0, 0, 0, 0))
                grad.setColorAt(1.0, QColor(8, 10, 14, 175))
                painter.fillRect(rect, grad)
        elif self._placeholder == "folder":
            painter.save()
            painter.translate(rect.center())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.palette().highlight())
            painter.drawRoundedRect(QRectF(-39, -29, 33, 18), 5, 5)
            painter.drawRoundedRect(QRectF(-39, -22, 78, 51), 6, 6)
            painter.setBrush(QColor("#eceae4"))
            painter.drawRoundedRect(QRectF(-34, -18, 68, 30), 3, 3)
            face = QLinearGradient(0, -13, 0, 30)
            face.setColorAt(0, QColor("#56575a"))
            face.setColorAt(1, QColor("#303135"))
            painter.setBrush(face)
            painter.setPen(QColor("#737477"))
            painter.drawRoundedRect(QRectF(-39, -13, 78, 43), 5, 5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.palette().highlight())
            painter.drawRoundedRect(QRectF(-30, -4, 21, 4), 2, 2)
            painter.restore()
        elif self._placeholder:
            painter.setPen(QColor("#b3b3b6"))
            f = QFont(self.font())
            f.setPointSize(10)
            f.setWeight(QFont.Weight.Medium)
            painter.setFont(f)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._placeholder)

        if self._badges:
            bf = QFont(self.font())
            bf.setPointSize(8)
            bf.setWeight(QFont.Weight.Bold)
            painter.setFont(bf)
            fm = painter.fontMetrics()
            pad_x, pad_y, margin = 7, 3, 7

            for corner, (text, bg, fg) in self._badges.items():
                tw = fm.horizontalAdvance(text) + pad_x * 2
                th = fm.height() + pad_y * 2
                if corner == "tl":
                    bx, by = margin, margin
                elif corner == "tr":
                    bx, by = rect.width() - tw - margin, margin
                elif corner == "bl":
                    bx, by = margin, rect.height() - th - margin
                else:
                    bx, by = rect.width() - tw - margin, rect.height() - th - margin
                brect = QRectF(bx, by, tw, th)
                bpath = QPainterPath()
                bpath.addRoundedRect(brect, 5.0, 5.0)
                painter.fillPath(bpath, bg or self.palette().highlight())
                painter.setPen(fg or self.palette().highlight().color())
                painter.drawText(brect, Qt.AlignmentFlag.AlignCenter, text)

        painter.end()


class KeyboardCard(QFrame):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class PosterCard(KeyboardCard):
    """Card vertical (proporção pôster 2:3) usado para pastas que têm imagem `grid`."""


    def __init__(self, item: dict, parent=None):
        super().__init__(parent)
        self.setAccessibleName(item.get("display_name") or item.get("name", ""))
        self.setObjectName("posterCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(176, 322)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 10)
        layout.setSpacing(6)

        self.cover = RoundedImageWidget("📁", radius=10, top_only=True)
        self.cover.setFixedSize(174, 246)
        meta = item.get("meta") or {}
        mtype = MEDIA_TYPE_LABELS.get(meta.get("media_type") or "", "")
        if mtype:
            self.cover.set_badge("tl", mtype.upper(), bg="", fg="#111315")

        total = int(item.get("total") or 0)
        watched = int(item.get("watched_count") or 0)
        if total > 0:
            if watched >= total:
                self.cover.set_badge("br", f"✓ {total}", bg="#d922863a", fg="#ffffff")
            elif watched > 0:
                self.cover.set_badge("br", f"{watched}/{total}", bg="#d9111620", fg="")
            else:
                self.cover.set_badge("br", f"{total} víd.", bg="#cc0d1117", fg="#eef1f7")

        rating = meta.get("rating")
        if rating is not None:
            self.cover.set_badge("tr", f"★ {rating:.1f}".replace(".", ","), bg="#d9111620", fg="")

        layout.addWidget(self.cover)

        if total > 0 and watched > 0:
            bar = QProgressBar()
            bar.setObjectName("cardBar")
            bar.setRange(0, 100)
            bar.setValue(int(min(watched / total, 1.0) * 100))
            bar.setTextVisible(False)
            bar.setFixedHeight(3)
            layout.addWidget(bar)

        title = item.get("display_name") or item.get("name") or ""
        lbl_title = QLabel(title)
        lbl_title.setObjectName("cardTitle")
        lbl_title.setWordWrap(True)
        lbl_title.setMaximumHeight(36)
        lbl_title.setToolTip(title)
        layout.addWidget(lbl_title)

        parts = []
        if meta.get("year"):
            parts.append(str(meta["year"]))
        sz = fmt_size(int(item.get("total_size_bytes") or 0))
        if sz:
            parts.append(sz)
        elif item.get("label"):
            parts.append(str(item["label"]))
        if not parts:
            parts.append(f"{total} vídeos")

        lbl_sub = QLabel(" · ".join(parts))
        lbl_sub.setObjectName("cardSub")
        layout.addWidget(lbl_sub)

    def set_pixmap(self, data: bytes) -> None:
        self.cover.set_pixmap_bytes(data)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class MediaCard(KeyboardCard):
    """Card horizontal 16:9 aprimorado para pastas sem `grid` e vídeos no modo Grade."""

    toggle_watched_requested = Signal(str, bool)

    def __init__(
        self,
        title: str,
        subtitle: str,
        progress: float = 0.0,
        is_folder: bool = False,
        video_id: str | None = None,
        watched: bool = False,
        duration: float = 0.0,
        resolution_tag: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self._video_id = video_id
        self._watched = watched
        self.setAccessibleName(title)
        self.setObjectName("mediaCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(236, 204)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 10)
        layout.setSpacing(6)

        self.thumb = RoundedImageWidget("folder" if is_folder else "▶ vídeo", radius=10, top_only=True)
        self.thumb.setFixedSize(234, 130)
        if resolution_tag:
            self.thumb.set_badge("tl", resolution_tag, bg="#cc10151f", fg="#eaedf3")
        if watched and not is_folder:
            self.thumb.set_badge("tr", "✓ Visto", bg="#d922863a", fg="#ffffff")
        dur_txt = fmt_duration_short(duration)
        if dur_txt and not is_folder:
            self.thumb.set_badge("br", dur_txt, bg="#d90d1117", fg="#eef1f7")
        layout.addWidget(self.thumb)

        if progress > 0.01:
            bar = QProgressBar()
            bar.setObjectName("cardBar")
            bar.setRange(0, 100)
            bar.setValue(int(min(progress, 1.0) * 100))
            bar.setTextVisible(False)
            bar.setFixedHeight(3)
            layout.addWidget(bar)

        lbl_title = QLabel(title)
        lbl_title.setObjectName("cardTitle")
        lbl_title.setWordWrap(True)
        lbl_title.setMaximumHeight(36)
        lbl_title.setToolTip(title)
        layout.addWidget(lbl_title)

        lbl_sub = QLabel(subtitle)
        lbl_sub.setObjectName("cardSub")
        layout.addWidget(lbl_sub)

    def set_pixmap(self, data: bytes) -> None:
        self.thumb.set_pixmap_bytes(data)

    def update_brief(self, duration: float = 0.0, resolution_tag: str = "") -> None:
        if resolution_tag:
            self.thumb.set_badge("tl", resolution_tag, bg="#cc10151f", fg="#eaedf3")
        dur_txt = fmt_duration_short(duration)
        if dur_txt:
            self.thumb.set_badge("br", dur_txt, bg="#d90d1117", fg="#eef1f7")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def contextMenuEvent(self, event):
        if not self._video_id:
            return
        menu = QMenu(self)
        if self._watched:
            act = menu.addAction("Desmarcar como assistido")
            act.triggered.connect(lambda: self.toggle_watched_requested.emit(self._video_id, False))
        else:
            act = menu.addAction("Marcar como assistido ✓")
            act.triggered.connect(lambda: self.toggle_watched_requested.emit(self._video_id, True))
        menu.exec(event.globalPos())


class EpisodeRow(KeyboardCard):
    """Linha de episódio/aula no modo Lista abaixo do Hero Card."""

    toggle_watched_requested = Signal(str, bool)

    def __init__(self, index: int, item: dict, parent=None):
        super().__init__(parent)
        self._video_id = item["id"]
        self._watched = bool(item.get("watched") or (item.get("progress") or 0.0) >= 0.90)
        self._item = dict(item)
        self.setAccessibleName(item["title"])
        self.setObjectName("episodeRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(82)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 14, 10)
        row.setSpacing(14)

        lbl_num = QLabel(f"{index:02d}")
        lbl_num.setFixedWidth(28)
        lbl_num.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_num.setStyleSheet("background: transparent; color: #b3b3b6; font-size: 13px; font-weight: 700;")
        row.addWidget(lbl_num)

        self.thumb = RoundedImageWidget("▶", radius=8, top_only=False)
        self.thumb.setFixedSize(124, 70)
        dur_txt = fmt_duration_short(float(item.get("duration") or 0.0))
        if dur_txt:
            self.thumb.set_badge("br", dur_txt, bg="#d90d1117", fg="#eef1f7")
        row.addWidget(self.thumb)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 2, 0, 2)
        info_col.setSpacing(5)

        self.lbl_title = QLabel(item["title"])
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.lbl_title.setStyleSheet(
            "background: transparent; font-size: 13.5px; font-weight: 600;"
            + (" color: #b3b3b6;" if self._watched else "")
        )
        info_col.addWidget(self.lbl_title)

        self.lbl_meta = QLabel(self._build_meta_text(item))
        self.lbl_meta.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.lbl_meta.setStyleSheet("background: transparent; font-size: 12px; color: #b3b3b6;")
        info_col.addWidget(self.lbl_meta)

        prog = float(item.get("progress") or 0.0)
        if 0.01 < prog < 0.95:
            bar_row = QHBoxLayout()
            bar_row.setContentsMargins(0, 0, 0, 0)
            bar = QProgressBar()
            bar.setObjectName("cardBar")
            bar.setRange(0, 100)
            bar.setValue(int(prog * 100))
            bar.setTextVisible(False)
            bar.setFixedSize(220, 4)
            bar_row.addWidget(bar)
            bar_row.addStretch(1)
            info_col.addLayout(bar_row)

        row.addLayout(info_col, stretch=1)

        self.btn_watched = QPushButton()
        self.btn_watched.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_watched.setFixedSize(34, 34)
        self.btn_watched.clicked.connect(self._on_toggle_watched)
        self._style_watched_btn()
        row.addWidget(self.btn_watched)

    def _build_meta_text(self, item: dict) -> str:
        parts = []
        dur = fmt_duration_short(float(item.get("duration") or 0.0))
        if dur:
            parts.append(dur)
        res = item.get("resolution_tag") or ""
        if res:
            parts.append(res)
        ext = item.get("ext") or ""
        if ext:
            parts.append(ext)
        sz = fmt_size(int(item.get("size_bytes") or 0))
        if sz:
            parts.append(sz)
        subs = item.get("subtitles") or []
        if subs:
            parts.append(f"{len(subs)} leg. externa" + ("s" if len(subs) > 1 else ""))
        if self._watched:
            parts.append("Assistido")
        elif float(item.get("progress") or 0.0) > 0.01:
            pct = int(round(float(item["progress"]) * 100))
            parts.append(f"{pct}% assistido")
        return " · ".join(parts) if parts else "vídeo"

    def _style_watched_btn(self) -> None:
        if self._watched:
            self.btn_watched.setText("✓")
            self.btn_watched.setToolTip("Assistido — clique para desmarcar")
            self.btn_watched.setStyleSheet(
                "QPushButton { background: rgba(62, 207, 142, 34); border: 1px solid transparent;"
                " border-radius: 17px; color: #3ecf8e; font-size: 14px; font-weight: 700; padding: 0; }"
                "QPushButton:focus { border-color: palette(highlight); }"
                "QPushButton:hover { background: rgba(62, 207, 142, 60); }"
            )
        else:
            self.btn_watched.setText("○")
            self.btn_watched.setToolTip("Marcar como assistido")
            self.btn_watched.setStyleSheet(
                "QPushButton { background: transparent; border: 1px solid transparent;"
                " border-radius: 17px; color: #b3b3b6; font-size: 14px; font-weight: 600; padding: 0; }"
                "QPushButton:focus { border-color: palette(highlight); }"
                "QPushButton:hover { color: palette(highlight); background: rgba(255,255,255,22); }"
            )

    def _on_toggle_watched(self) -> None:
        self.toggle_watched_requested.emit(self._video_id, not self._watched)

    def update_brief(self, duration: float = 0.0, resolution_tag: str = "") -> None:
        if duration > 0:
            self._item["duration"] = duration
            self.thumb.set_badge("br", fmt_duration_short(duration), bg="#d90d1117", fg="#eef1f7")
        if resolution_tag:
            self._item["resolution_tag"] = resolution_tag
        self.lbl_meta.setText(self._build_meta_text(self._item))

    def set_pixmap(self, data: bytes) -> None:
        self.thumb.set_pixmap_bytes(data)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child is not self.btn_watched:
                self.clicked.emit()
        super().mousePressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        if self._watched:
            act = menu.addAction("Desmarcar como assistido")
            act.triggered.connect(lambda: self.toggle_watched_requested.emit(self._video_id, False))
        else:
            act = menu.addAction("Marcar como assistido ✓")
            act.triggered.connect(lambda: self.toggle_watched_requested.emit(self._video_id, True))
        menu.exec(event.globalPos())


class QueueCard(KeyboardCard):
    """Card da fila lateral no Player com thumbnail + título legível + progresso."""


    def __init__(self, item: dict, active: bool = False, parent=None):
        super().__init__(parent)
        self.setAccessibleName(item["title"])
        self.setObjectName("queueCardActive" if active else "queueCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"<span>{escape(item['title'])}</span>")
        self.setFixedWidth(264)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(7, 7, 8, 7)
        outer.setSpacing(5)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(9)

        self.thumb = RoundedImageWidget("▶", radius=6, top_only=False)
        self.thumb.setFixedSize(94, 54)
        dur = fmt_duration_short(float(item.get("duration") or 0.0))
        if dur:
            self.thumb.set_badge("br", dur, bg="#d90d1117", fg="#eef1f7")
        row.addWidget(self.thumb)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)

        lbl_title = QLabel(item["title"])
        lbl_title.setTextFormat(Qt.TextFormat.PlainText)
        lbl_title.setWordWrap(True)
        lbl_title.setMaximumHeight(34)
        lbl_title.setStyleSheet(
            "background: transparent; font-size: 12px; font-weight: "
            + ("700;" if active else "600;")
        )
        col.addWidget(lbl_title)

        watched = bool(item.get("watched") or (item.get("progress") or 0.0) >= 0.90)
        if active:
            sub_txt = "▶ Tocando agora"
            sub_color = "palette(highlight)"
        elif watched:
            sub_txt = "✓ Assistido"
            sub_color = "#3ecf8e"
        else:
            sub_txt = item.get("resolution_tag") or item.get("ext") or "Na fila"
            sub_color = "#b3b3b6"

        lbl_sub = QLabel(sub_txt)
        lbl_sub.setStyleSheet(f"background: transparent; font-size: 12px; font-weight: 600; color: {sub_color};")
        col.addWidget(lbl_sub)
        col.addStretch(1)

        row.addLayout(col, stretch=1)
        outer.addLayout(row)

        prog = float(item.get("progress") or 0.0)
        if prog > 0.01:
            bar = QProgressBar()
            bar.setObjectName("cardBar")
            bar.setRange(0, 100)
            bar.setValue(int(min(prog, 1.0) * 100))
            bar.setTextVisible(False)
            bar.setFixedHeight(3)
            outer.addWidget(bar)

    def set_pixmap(self, data: bytes) -> None:
        self.thumb.set_pixmap_bytes(data)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ResponsiveGrid(QWidget):
    """Grade que recalcula automaticamente o número de colunas ao redimensionar a janela."""

    def __init__(self, card_width: int, spacing: int = 14, parent=None):
        super().__init__(parent)
        self._card_width = card_width
        self._spacing = spacing
        self._cards: list[QWidget] = []
        self._cols = 0
        from PySide6.QtWidgets import QGridLayout
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(spacing)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_cards(self, cards: list[QWidget]) -> None:
        self._cards = list(cards)
        self._cols = 0
        self.relayout()

    def relayout(self) -> None:
        avail = self.width()
        if avail < self._card_width:
            avail = 960
        cols = max(1, (avail + self._spacing) // (self._card_width + self._spacing))
        if cols == self._cols and self._grid.count() == len(self._cards):
            return
        self._cols = cols

        while self._grid.count():
            self._grid.takeAt(0)

        for idx, card in enumerate(self._cards):
            self._grid.addWidget(card, idx // cols, idx % cols, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        for c in range(cols):
            self._grid.setColumnStretch(c, 0)
        self._grid.setColumnStretch(cols, 1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.relayout()
