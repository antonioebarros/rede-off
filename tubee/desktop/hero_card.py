"""Hero Card cinematográfico com banner de fundo, capa grid, informações e MediaInfo."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from themes import (
    LANG_FLAGS,
    MEDIA_TYPE_LABELS,
    STATUS_LABELS,
    THEME_TOKENS,
    fmt_duration_long,
    fmt_size,
)
from widgets import FlowContainer, RoundedImageWidget


def _blur_pixmap(pix: QPixmap, radius: float = 22.0) -> QPixmap:
    """Cria uma versão suavemente desfocada de um QPixmap para fallback de banner."""
    if pix.isNull():
        return pix
    small = pix.scaled(360, 220, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(small)
    blur = QGraphicsBlurEffect()
    blur.setBlurRadius(radius)
    item.setGraphicsEffect(blur)
    scene.addItem(item)
    out = QPixmap(small.size())
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    scene.render(p, QRectF(out.rect()), QRectF(small.rect()))
    p.end()
    return out


def _make_pill(text: str, bg: str, border: str, fg: str, bold: bool = True) -> QLabel:
    lbl = QLabel(text)
    weight = "700" if bold else "500"
    lbl.setStyleSheet(
        f"background: {bg}; border: 1px solid {border}; border-radius: 6px;"
        f" padding: 3px 9px; color: {fg}; font-size: 11.5px; font-weight: {weight};"
    )
    lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    lbl.adjustSize()
    return lbl


class HeroCardWidget(QFrame):
    """Card principal de obra/anime/filme/curso com banner, capa vertical, ações e MediaInfo."""

    play_requested = Signal(str)
    edit_requested = Signal()
    crumb_clicked = Signal(str)
    mediainfo_toggled = Signal(bool)

    def __init__(
        self,
        cat_data: dict,
        theme_key: str = "tubee",
        show_mediainfo: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.cat_data = cat_data
        self._theme_key = theme_key
        self._show_mediainfo = show_mediainfo
        self._banner_pix: QPixmap | None = None
        self._banner_scaled: QPixmap | None = None
        self._banner_scaled_size = QSize()
        self._has_real_banner = False
        self._synopsis_expanded = False
        self._full_synopsis = ""

        self.setObjectName("heroCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setStyleSheet("QFrame#heroCard { background: transparent; border: none; }")

        self._build_ui()

    def _tokens(self) -> dict[str, str]:
        return THEME_TOKENS.get(self._theme_key, THEME_TOKENS["tubee"])

    def set_theme(self, theme_key: str) -> None:
        self._theme_key = theme_key
        self.update()

    def set_grid_bytes(self, data: bytes) -> None:
        if self.poster.set_pixmap_bytes(data):
            if not self._has_real_banner and self.poster.pixmap() is not None:
                self._banner_pix = _blur_pixmap(self.poster.pixmap(), radius=26.0)
                self._banner_scaled = None
                self.update()

    def set_banner_bytes(self, data: bytes) -> None:
        pix = QPixmap()
        if pix.loadFromData(data):
            self._has_real_banner = True
            self._banner_pix = pix
            self._banner_scaled = None
            self.update()

    def set_fallback_thumb_bytes(self, data: bytes) -> None:
        if self.poster.pixmap() is None:
            self.poster.set_pixmap_bytes(data)
        if not self._has_real_banner and self._banner_pix is None:
            pix = QPixmap()
            if pix.loadFromData(data):
                self._banner_pix = _blur_pixmap(pix, radius=24.0)
                self._banner_scaled = None
                self.update()

    def _pick_target_video(self) -> tuple[str | None, str]:
        videos = self.cat_data.get("videos") or []
        if not videos:
            return None, "▶ Assistir"
        # 1) Vídeo começado e ainda não terminado
        for idx, v in enumerate(videos, 1):
            prog = float(v.get("progress") or 0.0)
            if 0.01 < prog < 0.90:
                return v["id"], f"▶ Continuar #{idx:02d}"
        # 2) Primeiro vídeo ainda não assistido (se algum já foi assistido)
        watched_any = any(bool(v.get("watched") or float(v.get("progress") or 0.0) >= 0.90) for v in videos)
        if watched_any:
            for idx, v in enumerate(videos, 1):
                if not (v.get("watched") or float(v.get("progress") or 0.0) >= 0.90):
                    return v["id"], f"▶ Próximo #{idx:02d}"
        # 3) Começar do primeiro
        return videos[0]["id"], "▶ Assistir"

    def _build_ui(self) -> None:
        tok = self._tokens()
        meta = self.cat_data.get("meta") or {}
        mtype = (meta.get("media_type") or "").lower()
        is_course = mtype == "curso"

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(16)

        # --- Corpo superior (Poster | Informações | Ações) ---
        body = QHBoxLayout()
        body.setSpacing(22)

        # Coluna esquerda: Capa vertical com moldura sutil
        left_col = QVBoxLayout()
        left_col.setSpacing(8)
        left_col.setAlignment(Qt.AlignmentFlag.AlignTop)

        poster_frame = QFrame()
        poster_frame.setFixedSize(170, 244)
        poster_frame.setStyleSheet(
            "QFrame { background: #0c1018; border: 1px solid rgba(255, 255, 255, 34); border-radius: 12px; }"
        )
        pf_lay = QVBoxLayout(poster_frame)
        pf_lay.setContentsMargins(1, 1, 1, 1)
        pf_lay.setSpacing(0)

        self.poster = RoundedImageWidget("🎬", radius=11, top_only=False, bg_color="#0c1018")
        self.poster.setFixedSize(166, 240)
        pf_lay.addWidget(self.poster)

        status_key = (meta.get("status") or "").lower()
        if status_key in STATUS_LABELS:
            badge_bg = "#d922863a" if status_key == "concluido" else "#d9e0b33a"
            badge_fg = "#ffffff" if status_key == "concluido" else "#171205"
            self.poster.set_badge("tl", STATUS_LABELS[status_key].upper(), bg=badge_bg, fg=badge_fg)
        elif mtype in MEDIA_TYPE_LABELS:
            self.poster.set_badge("tl", MEDIA_TYPE_LABELS[mtype].upper(), bg="#d9e0b33a", fg="#171205")

        total_sz = fmt_size(int(self.cat_data.get("total_size_bytes") or 0))
        if total_sz:
            self.poster.set_badge("br", total_sz, bg="#e00d1117", fg="#eef1f7")

        left_col.addWidget(poster_frame)
        body.addLayout(left_col)

        # Coluna central: Breadcrumb + Título + Pills + Gêneros + Sinopse
        center_col = QVBoxLayout()
        center_col.setSpacing(9)
        center_col.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Linha superior: Breadcrumb + duração média
        crumb_row = QHBoxLayout()
        crumb_row.setContentsMargins(0, 0, 0, 0)
        crumb_row.setSpacing(4)

        btn_home = QPushButton("INÍCIO")
        btn_home.setObjectName("crumbBtn")
        btn_home.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_home.setStyleSheet(
            "QPushButton { background: transparent; border: none; padding: 0; color: #b4bece;"
            " font-size: 11px; font-weight: 700; letter-spacing: 0.5px; }"
            "QPushButton:hover { color: #f2ca5b; }"
        )
        btn_home.clicked.connect(lambda: self.crumb_clicked.emit(""))
        crumb_row.addWidget(btn_home)

        crumbs = self.cat_data.get("crumbs") or []
        for idx, c in enumerate(crumbs[:-1]):
            sep = QLabel("›")
            sep.setStyleSheet("background: transparent; color: #6f7a8e; font-size: 11px; padding: 0 2px;")
            crumb_row.addWidget(sep)
            btn_c = QPushButton(c["name"].upper())
            btn_c.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_c.setStyleSheet(
                "QPushButton { background: transparent; border: none; padding: 0; color: #b4bece;"
                " font-size: 11px; font-weight: 700; letter-spacing: 0.5px; }"
                "QPushButton:hover { color: #f2ca5b; }"
            )
            btn_c.clicked.connect(lambda _checked=False, cid=c["id"]: self.crumb_clicked.emit(cid))
            crumb_row.addWidget(btn_c)

        self.lbl_top_meta = QLabel()
        self.lbl_top_meta.setStyleSheet(
            "background: transparent; color: #9aa5b8; font-size: 11px; font-weight: 600; letter-spacing: 0.4px;"
        )
        total_count = int(self.cat_data.get("total") or len(self.cat_data.get("videos") or []))
        unit = "AULAS" if is_course else "VÍDEOS"
        if total_count > 0:
            self.lbl_top_meta.setText(f" · {total_count} {unit}")
        crumb_row.addWidget(self.lbl_top_meta)
        crumb_row.addStretch(1)
        center_col.addLayout(crumb_row)

        # Título + Ano
        display_name = self.cat_data.get("display_name") or self.cat_data.get("name") or ""
        year = (meta.get("year") or "").strip()
        title_html = f'<span style="color:#f5f7fb;">{self._esc(display_name)}</span>'
        if year:
            title_html += f' <span style="color:#9ba6ba; font-weight:400;">({self._esc(year)})</span>'
        lbl_title = QLabel(title_html)
        lbl_title.setWordWrap(True)
        lbl_title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        lbl_title.setStyleSheet("background: transparent; font-size: 22px; font-weight: 800; padding: 2px 0;")
        center_col.addWidget(lbl_title)

        # Pílulas técnicas (preenchidas quando MediaInfo chegar + dados iniciais)
        self.tech_pills_box = FlowContainer(h_spacing=7, v_spacing=6)
        if mtype in MEDIA_TYPE_LABELS:
            self.tech_pills_box.add_widget(
                _make_pill(MEDIA_TYPE_LABELS[mtype], "rgba(224,179,58,36)", "rgba(224,179,58,120)", "#f4d16c")
            )
        center_col.addWidget(self.tech_pills_box)

        # Gêneros / Criador / Instrutor
        genres = [g.strip() for g in (meta.get("genres") or "").split(",") if g.strip()]
        creator = (meta.get("creator") or "").strip()
        if genres or creator:
            meta_row = FlowContainer(h_spacing=7, v_spacing=6)
            if creator:
                prefix = "Instrutor" if is_course else "Estúdio / Autor"
                meta_row.add_widget(
                    _make_pill(f"{prefix}: {creator}", "rgba(255,255,255,14)", "rgba(255,255,255,34)", "#e4e9f2", bold=False)
                )
            if genres:
                label_g = "Temas" if is_course else "Gêneros"
                meta_row.add_widget(
                    _make_pill(
                        f"{label_g}: {', '.join(genres)}",
                        "rgba(255,255,255,14)",
                        "rgba(255,255,255,34)",
                        "#e4e9f2",
                        bold=False,
                    )
                )
            center_col.addWidget(meta_row)

        # Barra de progresso do curso (ou nota pessoal)
        total_v = int(self.cat_data.get("total") or len(self.cat_data.get("videos") or []))
        watched_v = int(self.cat_data.get("watched_count") or 0)
        if is_course and total_v > 0:
            pct = int(round((watched_v / total_v) * 100))
            cbox = QFrame()
            cbox.setStyleSheet(
                "background: rgba(15, 19, 27, 165); border: 1px solid rgba(255,255,255,26);"
                " border-radius: 9px;"
            )
            cl = QVBoxLayout(cbox)
            cl.setContentsMargins(12, 9, 12, 9)
            cl.setSpacing(6)
            ch = QHBoxLayout()
            l1 = QLabel(f"Progresso do curso: {watched_v} de {total_v} aulas concluídas")
            l1.setStyleSheet("background: transparent; border: none; color: #e6ebf5; font-size: 12px; font-weight: 600;")
            l2 = QLabel(f"{pct}%")
            l2.setStyleSheet(f"background: transparent; border: none; color: {tok['accent']}; font-size: 12px; font-weight: 800;")
            ch.addWidget(l1)
            ch.addStretch(1)
            ch.addWidget(l2)
            cl.addLayout(ch)
            pbar = QProgressBar()
            pbar.setRange(0, 100)
            pbar.setValue(pct)
            pbar.setTextVisible(False)
            pbar.setFixedHeight(6)
            pbar.setStyleSheet(
                f"QProgressBar {{ background: rgba(255,255,255,22); border: none; border-radius: 3px; }}"
                f"QProgressBar::chunk {{ background: {tok['accent']}; border-radius: 3px; }}"
            )
            cl.addWidget(pbar)
            center_col.addWidget(cbox)

        rating = meta.get("rating")
        if rating is not None:
            stars_n = max(0, min(5, int(float(rating) / 2.0 + 0.5)))
            stars_str = "★" * stars_n + "☆" * (5 - stars_n)
            rbox = QFrame()
            rbox.setStyleSheet(
                "background: rgba(15, 19, 27, 165); border: 1px solid rgba(255,255,255,24); border-radius: 8px;"
            )
            rl = QHBoxLayout(rbox)
            rl.setContentsMargins(11, 6, 12, 6)
            rl.setSpacing(10)
            rl_num = QLabel(f"{float(rating):.1f}".replace(".", ",") + " / 10")
            rl_num.setStyleSheet("background: transparent; border: none; color: #f2ca5b; font-size: 14px; font-weight: 800;")
            rl_stars = QLabel(stars_str)
            rl_stars.setStyleSheet("background: transparent; border: none; color: #f2ca5b; font-size: 14px; letter-spacing: 2px;")
            rl_lbl = QLabel("SUA NOTA")
            rl_lbl.setStyleSheet("background: transparent; border: none; color: #95a0b4; font-size: 10px; font-weight: 700;")
            rl.addWidget(rl_lbl)
            rl.addWidget(rl_num)
            rl.addWidget(rl_stars)
            rl.addStretch(1)
            rbox.setMaximumWidth(280)
            rbox.setFixedHeight(36)
            center_col.addWidget(rbox)

        # Sinopse / Descrição
        synopsis = (meta.get("synopsis") or "").strip()
        self._full_synopsis = synopsis
        if synopsis:
            self.lbl_synopsis = QLabel()
            self.lbl_synopsis.setWordWrap(True)
            self.lbl_synopsis.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            self.lbl_synopsis.setStyleSheet(
                "background: transparent; color: #cfd6e3; font-size: 12.5px;"
            )
            center_col.addWidget(self.lbl_synopsis)
            if len(synopsis) > 240:
                self.btn_more_syn = QPushButton("Ler mais")
                self.btn_more_syn.setCursor(Qt.CursorShape.PointingHandCursor)
                self.btn_more_syn.setStyleSheet(
                    "QPushButton { background: transparent; border: none; padding: 0; color: #f2ca5b;"
                    " font-size: 11.5px; font-weight: 600; text-align: left; }"
                    "QPushButton:hover { color: #ffe082; }"
                )
                self.btn_more_syn.clicked.connect(self._toggle_synopsis)
                center_col.addWidget(self.btn_more_syn, alignment=Qt.AlignmentFlag.AlignLeft)
            else:
                self.btn_more_syn = None
            self._refresh_synopsis()
        else:
            hint = QLabel("Sem sinopse cadastrada — clique em \"Editar informações\" para adicionar detalhes da obra ou curso.")
            hint.setWordWrap(True)
            hint.setStyleSheet("background: transparent; color: #8c96aa; font-size: 12px; font-style: italic;")
            center_col.addWidget(hint)

        center_col.addStretch(1)
        body.addLayout(center_col, stretch=1)

        # Coluna direita: CTA principal + mini cards de métricas + botão Editar
        right_col = QVBoxLayout()
        right_col.setSpacing(10)
        right_col.setAlignment(Qt.AlignmentFlag.AlignTop)

        target_vid, play_label = self._pick_target_video()
        btn_play = QPushButton(play_label)
        btn_play.setObjectName("btnGold")
        btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_play.setMinimumSize(196, 40)
        if target_vid:
            btn_play.clicked.connect(lambda _c=False, vid=target_vid: self.play_requested.emit(vid))
        else:
            btn_play.setEnabled(False)
        right_col.addWidget(btn_play)

        # Caixas compactas de métricas (inspiradas na coluna direita da referência)
        stats_row = QHBoxLayout()
        stats_row.setSpacing(7)
        pct_total = int(round((watched_v / total_v) * 100)) if total_v > 0 else 0
        stats_row.addWidget(self._stat_tile(str(total_v), "AULAS" if is_course else "VÍDEOS", "#5fa8ff"))
        stats_row.addWidget(self._stat_tile(str(watched_v), "VISTOS", "#3ecf8e"))
        stats_row.addWidget(self._stat_tile(f"{pct_total}%", "CONCLUÍDO", "#f2ca5b"))
        right_col.addLayout(stats_row)

        btn_edit = QPushButton("✏ Editar informações")
        btn_edit.setObjectName("btnSecondary")
        btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_edit.setMinimumHeight(35)
        btn_edit.clicked.connect(self.edit_requested.emit)
        right_col.addWidget(btn_edit)

        right_col.addStretch(1)
        body.addLayout(right_col)

        root.addLayout(body)

        # --- Divisor + Bloco MEDIAINFO ---
        sep_line = QFrame()
        sep_line.setFixedHeight(1)
        sep_line.setStyleSheet("background: rgba(255, 255, 255, 24); border: none;")
        root.addWidget(sep_line)

        mi_hdr = QHBoxLayout()
        mi_hdr.setContentsMargins(0, 0, 0, 0)
        lbl_mi = QLabel("MEDIAINFO")
        lbl_mi.setStyleSheet(
            "background: transparent; color: #96a2b8; font-size: 10.5px; font-weight: 800; letter-spacing: 1px;"
        )
        self.btn_mi_toggle = QPushButton()
        self.btn_mi_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mi_toggle.setStyleSheet(
            "QPushButton { background: transparent; border: none; padding: 2px 4px; color: #7bb6ff;"
            " font-size: 11.5px; font-weight: 600; }"
            "QPushButton:hover { color: #a8d0ff; }"
        )
        self.btn_mi_toggle.clicked.connect(self._toggle_mediainfo)
        mi_hdr.addWidget(lbl_mi)
        mi_hdr.addStretch(1)
        mi_hdr.addWidget(self.btn_mi_toggle)
        root.addLayout(mi_hdr)

        self.mi_body = QWidget()
        self.mi_body.setStyleSheet("background: transparent;")
        self.mi_layout = QHBoxLayout(self.mi_body)
        self.mi_layout.setContentsMargins(0, 0, 0, 0)
        self.mi_layout.setSpacing(22)

        self.lbl_mi_loading = QLabel("Lendo informações técnicas dos vídeos (ffprobe)...")
        self.lbl_mi_loading.setStyleSheet("background: transparent; color: #8c96aa; font-size: 12px;")
        self.mi_layout.addWidget(self.lbl_mi_loading)
        root.addWidget(self.mi_body)

        self._apply_mediainfo_visibility()

    def _stat_tile(self, value: str, label: str, accent: str) -> QFrame:
        f = QFrame()
        f.setFixedSize(62, 54)
        f.setStyleSheet(
            "background: rgba(15, 19, 28, 175); border: 1px solid rgba(255, 255, 255, 26); border-radius: 8px;"
        )
        l = QVBoxLayout(f)
        l.setContentsMargins(4, 6, 4, 5)
        l.setSpacing(1)
        l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v = QLabel(value)
        v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.setStyleSheet(f"background: transparent; border: none; color: {accent}; font-size: 14px; font-weight: 800;")
        t = QLabel(label)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setStyleSheet("background: transparent; border: none; color: #95a0b4; font-size: 8.5px; font-weight: 700;")
        l.addWidget(v)
        l.addWidget(t)
        return f

    def _refresh_synopsis(self) -> None:
        if self._synopsis_expanded or len(self._full_synopsis) <= 240:
            self.lbl_synopsis.setText(self._full_synopsis)
            if self.btn_more_syn:
                self.btn_more_syn.setText("Mostrar menos")
        else:
            self.lbl_synopsis.setText(self._full_synopsis[:240].rstrip() + "…")
            if self.btn_more_syn:
                self.btn_more_syn.setText("Ler mais")

    def _toggle_synopsis(self) -> None:
        self._synopsis_expanded = not self._synopsis_expanded
        self._refresh_synopsis()

    def _apply_mediainfo_visibility(self) -> None:
        self.mi_body.setVisible(self._show_mediainfo)
        self.btn_mi_toggle.setText("Ocultar MediaInfo ▴" if self._show_mediainfo else "Ver MediaInfo ▾")

    def _toggle_mediainfo(self) -> None:
        self._show_mediainfo = not self._show_mediainfo
        self._apply_mediainfo_visibility()
        self.mediainfo_toggled.emit(self._show_mediainfo)

    def apply_mediainfo(self, data: dict) -> None:
        """Atualiza pílulas técnicas e bloco MEDIAINFO assim que o backend responder."""
        # Atualiza duração no topo
        meta = self.cat_data.get("meta") or {}
        is_course = (meta.get("media_type") or "").lower() == "curso"
        total_count = int(self.cat_data.get("total") or 0)
        parts = []
        if total_count > 0:
            parts.append(f"{total_count} {'AULAS' if is_course else 'VÍDEOS'}")
        dur_ref = float(data.get("total_duration") or 0.0) if is_course else float(data.get("avg_duration") or 0.0)
        if not dur_ref:
            dur_ref = float(data.get("avg_duration") or 0.0)
        dur_str = fmt_duration_long(dur_ref)
        if dur_str:
            prefix = "TOTAL " if (is_course and data.get("total_duration")) else ""
            parts.append(f"{prefix}{dur_str.upper()}")
        if parts:
            self.lbl_top_meta.setText(" · " + " · ".join(parts))

        # Atualiza pílulas técnicas (1080p, HEVC/AVC, MKV, FLAC, 10-bit...)
        self.tech_pills_box.clear()
        mtype = (meta.get("media_type") or "").lower()
        if mtype in MEDIA_TYPE_LABELS:
            self.tech_pills_box.add_widget(
                _make_pill(MEDIA_TYPE_LABELS[mtype], "rgba(224,179,58,36)", "rgba(224,179,58,120)", "#f4d16c")
            )
        vinfo = data.get("video") or {}
        audio_tracks = data.get("audio") or []
        sub_tracks = data.get("subtitles") or []

        if vinfo.get("resolution_tag"):
            self.tech_pills_box.add_widget(
                _make_pill(vinfo["resolution_tag"], "rgba(255,255,255,22)", "rgba(255,255,255,60)", "#ffffff")
            )
        if vinfo.get("codec_label"):
            self.tech_pills_box.add_widget(
                _make_pill(vinfo["codec_label"], "rgba(255,255,255,14)", "rgba(255,255,255,36)", "#dfe6f2")
            )
        if vinfo.get("bit_depth") and int(vinfo["bit_depth"]) >= 10:
            self.tech_pills_box.add_widget(
                _make_pill(f"{vinfo['bit_depth']}-bit", "rgba(95,168,255,28)", "rgba(95,168,255,80)", "#9ecaff")
            )
        if audio_tracks and audio_tracks[0].get("codec_label"):
            self.tech_pills_box.add_widget(
                _make_pill(audio_tracks[0]["codec_label"], "rgba(255,255,255,14)", "rgba(255,255,255,36)", "#dfe6f2")
            )
        if data.get("container"):
            self.tech_pills_box.add_widget(
                _make_pill(data["container"], "rgba(255,255,255,12)", "rgba(255,255,255,30)", "#c8d2e3")
            )

        # Reconstrói colunas do bloco MEDIAINFO
        while self.mi_layout.count():
            item = self.mi_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        if not data.get("has_info"):
            msg = data.get("_error") or "Sem vídeos analisáveis nesta pasta."
            empty = QLabel(msg)
            empty.setWordWrap(True)
            empty.setStyleSheet("background: transparent; color: #8c96aa; font-size: 12px;")
            self.mi_layout.addWidget(empty)
            return

        # Coluna 1: VÍDEO
        col_v = QWidget()
        col_v.setStyleSheet("background: transparent;")
        lv = QVBoxLayout(col_v)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(4)
        lv.addWidget(self._mi_section_title("VÍDEO"))

        v_parts = []
        if vinfo.get("codec_label"):
            prof = f" ({vinfo['profile']})" if vinfo.get("profile") else ""
            v_parts.append(f"{vinfo['codec_label']}{prof}")
        if vinfo.get("width") and vinfo.get("height"):
            v_parts.append(f"{vinfo['width']}×{vinfo['height']}")
        if vinfo.get("aspect_ratio"):
            v_parts.append(vinfo["aspect_ratio"])
        if vinfo.get("fps"):
            v_parts.append(f"{vinfo['fps']} FPS")
        if vinfo.get("bit_depth"):
            v_parts.append(f"{vinfo['bit_depth']} bits")
        if vinfo.get("bitrate_kbps"):
            kbps = int(vinfo["bitrate_kbps"])
            v_parts.append(f"{kbps / 1000:.1f} Mb/s" if kbps >= 1000 else f"{kbps} kb/s")

        lbl_v = QLabel(" · ".join(v_parts) if v_parts else "—")
        lbl_v.setWordWrap(True)
        lbl_v.setStyleSheet("background: transparent; color: #dfe5f0; font-size: 12px; font-weight: 500;")
        lv.addWidget(lbl_v)
        lv.addStretch(1)
        self.mi_layout.addWidget(col_v, stretch=4)

        # Coluna 2: ÁUDIO
        col_a = QWidget()
        col_a.setStyleSheet("background: transparent;")
        la = QVBoxLayout(col_a)
        la.setContentsMargins(0, 0, 0, 0)
        la.setSpacing(6)
        hdr_a = f"ÁUDIO  {len(audio_tracks)} {'FAIXA' if len(audio_tracks) == 1 else 'FAIXAS'}"
        la.addWidget(self._mi_section_title(hdr_a))

        if not audio_tracks:
            na = QLabel("Sem faixa de áudio detectada")
            na.setStyleSheet("background: transparent; color: #8c96aa; font-size: 11.5px;")
            la.addWidget(na)
        else:
            for tr in audio_tracks[:4]:
                flag = LANG_FLAGS.get(tr.get("lang") or "", "🔊")
                lang_lbl = tr.get("lang_label") or "Áudio"
                if tr.get("title") and tr["title"].lower() != lang_lbl.lower():
                    name_txt = f"{flag} {lang_lbl} · {tr['title']}"
                else:
                    name_txt = f"{flag} {lang_lbl}"
                if tr.get("default"):
                    name_txt += '  <span style="color:#6db3ff; font-size:10px; font-weight:800;">PADRÃO</span>'
                lt = QLabel(name_txt)
                lt.setStyleSheet("background: transparent; color: #eef2f8; font-size: 12px; font-weight: 600;")
                la.addWidget(lt)

                aparts = [tr.get("codec_label") or ""]
                if tr.get("channels_label"):
                    aparts.append(tr["channels_label"])
                if tr.get("bitrate_kbps"):
                    aparts.append(f"{tr['bitrate_kbps']} kb/s")
                ls = QLabel(" · ".join(p for p in aparts if p))
                ls.setStyleSheet("background: transparent; color: #95a0b4; font-size: 11px;")
                la.addWidget(ls)
            if len(audio_tracks) > 4:
                more = QLabel(f"+ {len(audio_tracks) - 4} faixas")
                more.setStyleSheet("background: transparent; color: #8c96aa; font-size: 11px;")
                la.addWidget(more)
        la.addStretch(1)
        self.mi_layout.addWidget(col_a, stretch=4)

        # Coluna 3: LEGENDAS
        col_s = QWidget()
        col_s.setStyleSheet("background: transparent;")
        ls_lay = QVBoxLayout(col_s)
        ls_lay.setContentsMargins(0, 0, 0, 0)
        ls_lay.setSpacing(6)
        ls_lay.addWidget(self._mi_section_title(f"LEGENDAS  {len(sub_tracks)}"))

        if not sub_tracks:
            ns = QLabel("Nenhuma legenda")
            ns.setStyleSheet("background: transparent; color: #8c96aa; font-size: 11.5px;")
            ls_lay.addWidget(ns)
        else:
            chips_w = FlowContainer(h_spacing=6, v_spacing=6)
            for st in sub_tracks[:10]:
                flag = LANG_FLAGS.get(st.get("lang") or "", "💬")
                txt = f"{flag} {st.get('lang_label') or 'Legenda'}"
                if st.get("forced"):
                    txt += " · FORÇADA"
                elif st.get("external"):
                    txt += " · EXTERNA"
                chips_w.add_widget(
                    _make_pill(txt, "rgba(255,255,255,14)", "rgba(255,255,255,30)", "#e4eaf4", bold=False)
                )
            if len(sub_tracks) > 10:
                chips_w.add_widget(
                    _make_pill(f"+{len(sub_tracks) - 10}", "rgba(255,255,255,10)", "rgba(255,255,255,24)", "#9aa5b8", bold=False)
                )
            ls_lay.addWidget(chips_w)
        ls_lay.addStretch(1)
        self.mi_layout.addWidget(col_s, stretch=4)

    def _mi_section_title(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(
            "background: transparent; color: #8b97ad; font-size: 10px; font-weight: 800; letter-spacing: 0.7px;"
        )
        return lbl

    @staticmethod
    def _esc(text: str) -> str:
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    def _ensure_scaled_banner(self, target: QSize) -> QPixmap | None:
        if self._banner_pix is None or self._banner_pix.isNull() or target.isEmpty():
            return None
        if self._banner_scaled is None or self._banner_scaled_size != target:
            scaled = self._banner_pix.scaled(
                target,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = max(0, (scaled.width() - target.width()) // 2)
            sy = max(0, (scaled.height() - target.height()) // 3)  # favorece parte superior (rostos)
            self._banner_scaled = scaled.copy(sx, sy, target.width(), target.height())
            self._banner_scaled_size = QSize(target)
        return self._banner_scaled

    def paintEvent(self, _event) -> None:
        tok = self._tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 14.0, 14.0)
        painter.setClipPath(path)

        # Fundo base
        painter.fillRect(rect, QColor(tok["hero_bg"]))

        # Banner de fundo
        scaled = self._ensure_scaled_banner(self.size())
        if scaled is not None:
            painter.drawPixmap(0, 0, scaled)

        # Gradiente cinematográfico horizontal (esquerda mais escura para leitura, direita deixa o banner aparecer)
        g_horiz = QLinearGradient(0, 0, rect.width(), 0)
        g_horiz.setColorAt(0.0, QColor(14, 18, 26, 240))
        g_horiz.setColorAt(0.42, QColor(14, 18, 26, 218))
        g_horiz.setColorAt(0.75, QColor(14, 18, 26, 158))
        g_horiz.setColorAt(1.0, QColor(14, 18, 26, 205))
        painter.fillRect(rect, g_horiz)

        # Gradiente vertical (escurece suavemente o rodapé onde fica o MediaInfo)
        g_vert = QLinearGradient(0, 0, 0, rect.height())
        g_vert.setColorAt(0.0, QColor(14, 18, 26, 70))
        g_vert.setColorAt(0.55, QColor(14, 18, 26, 110))
        g_vert.setColorAt(1.0, QColor(14, 18, 26, 238))
        painter.fillRect(rect, g_vert)

        # Borda sutil
        painter.setClipping(False)
        pen = QPen(QColor(tok["hero_border"]))
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.end()
