"""Dialog de edição de metadados da obra/curso e upload de capa (grid) / banner."""
from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from api_client import TubeeClient, TubeeError
from themes import MEDIA_TYPE_LABELS, STATUS_LABELS
from widgets import RoundedImageWidget


class MetaEditDialog(QDialog):
    """Permite editar informações da obra/curso e enviar/restaurar capa `grid` e fundo `banner`."""

    def __init__(self, client: TubeeClient, cat_data: dict, parent=None):
        super().__init__(parent)
        self.client = client
        self.cat_id = cat_data["id"]
        self.cat_data = cat_data
        self.art_changed = False
        self.meta_saved = False

        self.setWindowTitle(f"Editar — {cat_data.get('display_name') or cat_data.get('name')}")
        self.resize(760, 620)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        hdr = QLabel(f"Personalizar: {cat_data.get('name', '')}")
        hdr.setStyleSheet("background: transparent; font-size: 17px; font-weight: 700;")
        root.addWidget(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        body_w = QWidget()
        body_w.setStyleSheet("background: transparent;")
        body_lay = QVBoxLayout(body_w)
        body_lay.setContentsMargins(0, 0, 8, 0)
        body_lay.setSpacing(16)

        # --- Seção 1: Informações da Obra / Curso ---
        meta = cat_data.get("meta") or {}

        form_box = QFrame()
        form_box.setStyleSheet(
            "QFrame { background: rgba(255,255,255,6); border: 1px solid rgba(255,255,255,22); border-radius: 10px; }"
        )
        form = QFormLayout(form_box)
        form.setContentsMargins(16, 14, 16, 14)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.inp_title = QLineEdit(meta.get("display_title") or "")
        self.inp_title.setPlaceholderText(cat_data.get("name") or "Nome de exibição (opcional)")
        form.addRow("Título:", self.inp_title)

        row_type_year = QHBoxLayout()
        row_type_year.setSpacing(10)

        self.cmb_type = QComboBox()
        self.cmb_type.addItem("Automático / Não definido", "")
        for key, label in MEDIA_TYPE_LABELS.items():
            self.cmb_type.addItem(label, key)
        idx_t = self.cmb_type.findData((meta.get("media_type") or "").lower())
        if idx_t >= 0:
            self.cmb_type.setCurrentIndex(idx_t)

        self.inp_year = QLineEdit(meta.get("year") or "")
        self.inp_year.setPlaceholderText("Ex: 1998 ou 2025")
        self.inp_year.setMaximumWidth(140)

        row_type_year.addWidget(self.cmb_type, stretch=1)
        lbl_y = QLabel("Ano:")
        lbl_y.setStyleSheet("background: transparent; border: none;")
        row_type_year.addWidget(lbl_y)
        row_type_year.addWidget(self.inp_year)
        form.addRow("Tipo:", row_type_year)

        self.inp_creator = QLineEdit(meta.get("creator") or "")
        self.inp_creator.setPlaceholderText("Estúdio, diretor ou instrutor / plataforma do curso")
        form.addRow("Estúdio / Instrutor:", self.inp_creator)

        self.inp_genres = QLineEdit(meta.get("genres") or "")
        self.inp_genres.setPlaceholderText("Ex: Animação, Anime, Drama, Sci-Fi  (ou Python, Backend)")
        form.addRow("Gêneros / Tags:", self.inp_genres)

        row_status_rating = QHBoxLayout()
        row_status_rating.setSpacing(10)

        self.cmb_status = QComboBox()
        self.cmb_status.addItem("Não definido", "")
        for key, label in STATUS_LABELS.items():
            self.cmb_status.addItem(label, key)
        idx_s = self.cmb_status.findData((meta.get("status") or "").lower())
        if idx_s >= 0:
            self.cmb_status.setCurrentIndex(idx_s)

        self.chk_rating = QCheckBox("Nota:")
        self.chk_rating.setStyleSheet("background: transparent; border: none;")
        self.spin_rating = QDoubleSpinBox()
        self.spin_rating.setRange(0.0, 10.0)
        self.spin_rating.setSingleStep(0.5)
        self.spin_rating.setDecimals(1)
        if meta.get("rating") is not None:
            self.chk_rating.setChecked(True)
            self.spin_rating.setValue(float(meta["rating"]))
            self.spin_rating.setEnabled(True)
        else:
            self.chk_rating.setChecked(False)
            self.spin_rating.setValue(8.0)
            self.spin_rating.setEnabled(False)
        self.chk_rating.toggled.connect(self.spin_rating.setEnabled)

        row_status_rating.addWidget(self.cmb_status, stretch=1)
        row_status_rating.addWidget(self.chk_rating)
        row_status_rating.addWidget(self.spin_rating)
        form.addRow("Status:", row_status_rating)

        self.inp_synopsis = QPlainTextEdit(meta.get("synopsis") or "")
        self.inp_synopsis.setPlaceholderText("Sinopse da obra ou descrição / ementa do curso...")
        self.inp_synopsis.setFixedHeight(104)
        form.addRow("Sinopse / Descrição:", self.inp_synopsis)

        body_lay.addWidget(form_box)

        # --- Seção 2: Imagens (Capa grid e Banner) ---
        art_box = QFrame()
        art_box.setStyleSheet(
            "QFrame { background: rgba(255,255,255,6); border: 1px solid rgba(255,255,255,22); border-radius: 10px; }"
        )
        art_lay = QVBoxLayout(art_box)
        art_lay.setContentsMargins(16, 14, 16, 14)
        art_lay.setSpacing(10)

        art_title = QLabel("Imagens da obra (Capa `grid` e Fundo `banner`)")
        art_title.setStyleSheet("background: transparent; border: none; font-size: 13.5px; font-weight: 700;")
        art_hint = QLabel(
            "Você pode colar arquivos chamados grid (.jpg, .png ou .webp) e banner (.jpg, .png ou .webp) "
            "direto na pasta de vídeos ou escolher imagens por aqui (salvas no banco local sem alterar seus arquivos)."
        )
        art_hint.setWordWrap(True)
        art_hint.setStyleSheet("background: transparent; border: none; color: #95a0b4; font-size: 11.5px;")
        art_lay.addWidget(art_title)
        art_lay.addWidget(art_hint)

        art_row = QHBoxLayout()
        art_row.setSpacing(18)

        # Grid preview + botões
        grid_col = QVBoxLayout()
        grid_col.setSpacing(7)
        lbl_g = QLabel("Capa principal (grid · 2:3)")
        lbl_g.setStyleSheet("background: transparent; border: none; font-size: 12px; font-weight: 600;")
        self.preview_grid = RoundedImageWidget("Sem capa", radius=8)
        self.preview_grid.setFixedSize(112, 162)
        btn_g_pick = QPushButton("Escolher capa...")
        btn_g_pick.setObjectName("btnSecondary")
        btn_g_pick.clicked.connect(lambda: self._pick_art("grid"))
        self.btn_g_reset = QPushButton("Remover capa do app")
        self.btn_g_reset.setVisible(bool(cat_data.get("grid_is_override")))
        self.btn_g_reset.clicked.connect(lambda: self._reset_art("grid"))
        grid_col.addWidget(lbl_g)
        grid_col.addWidget(self.preview_grid)
        grid_col.addWidget(btn_g_pick)
        grid_col.addWidget(self.btn_g_reset)
        grid_col.addStretch(1)
        art_row.addLayout(grid_col)

        # Banner preview + botões
        banner_col = QVBoxLayout()
        banner_col.setSpacing(7)
        lbl_b = QLabel("Banner de fundo (banner · 16:9)")
        lbl_b.setStyleSheet("background: transparent; border: none; font-size: 12px; font-weight: 600;")
        self.preview_banner = RoundedImageWidget("Sem banner", radius=8)
        self.preview_banner.setFixedSize(290, 162)
        b_btns = QHBoxLayout()
        b_btns.setSpacing(8)
        btn_b_pick = QPushButton("Escolher banner...")
        btn_b_pick.setObjectName("btnSecondary")
        btn_b_pick.clicked.connect(lambda: self._pick_art("banner"))
        self.btn_b_reset = QPushButton("Remover banner do app")
        self.btn_b_reset.setVisible(bool(cat_data.get("banner_is_override")))
        self.btn_b_reset.clicked.connect(lambda: self._reset_art("banner"))
        b_btns.addWidget(btn_b_pick)
        b_btns.addWidget(self.btn_b_reset)
        b_btns.addStretch(1)
        banner_col.addWidget(lbl_b)
        banner_col.addWidget(self.preview_banner)
        banner_col.addLayout(b_btns)
        banner_col.addStretch(1)
        art_row.addLayout(banner_col, stretch=1)

        art_lay.addLayout(art_row)
        body_lay.addWidget(art_box)

        scroll.setWidget(body_w)
        root.addWidget(scroll, stretch=1)

        # --- Rodapé de ações ---
        footer = QHBoxLayout()
        footer.setSpacing(10)
        footer.addStretch(1)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Salvar informações")
        btn_save.setObjectName("btnGold")
        btn_save.clicked.connect(self._save)
        footer.addWidget(btn_cancel)
        footer.addWidget(btn_save)
        root.addLayout(footer)

        self._load_current_previews()

    def _load_current_previews(self) -> None:
        if self.cat_data.get("grid_url"):
            data = self.client.get_bytes(self.cat_data["grid_url"], timeout=4.0)
            if data:
                self.preview_grid.set_pixmap_bytes(data)
        if self.cat_data.get("banner_url"):
            data = self.client.get_bytes(self.cat_data["banner_url"], timeout=4.0)
            if data:
                self.preview_banner.set_pixmap_bytes(data)

    def _pick_art(self, kind: str) -> None:
        title = "Escolher capa (grid)" if kind == "grid" else "Escolher banner de fundo"
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            title,
            "",
            "Imagens (*.jpg *.jpeg *.png *.webp *.JPG *.JPEG *.PNG *.WEBP);;Todos os arquivos (*)",
        )
        if not path_str:
            return
        try:
            raw = Path(path_str).read_bytes()
            self.client.upload_category_art(self.cat_id, kind, raw)
            self.art_changed = True
            if kind == "grid":
                self.preview_grid.set_pixmap_bytes(raw)
                self.btn_g_reset.setVisible(True)
            else:
                self.preview_banner.set_pixmap_bytes(raw)
                self.btn_b_reset.setVisible(True)
        except TubeeError as e:
            msg = str(e)
            if e.status == 404 and msg.strip().lower() == "not found":
                msg = (
                    "O servidor do Tubee ainda está na versão antiga.\n\n"
                    "Rode './tubee atualizar' na pasta do Tubee para ativar capas, banners, metadados e MediaInfo."
                )
            QMessageBox.warning(self, "Erro ao enviar imagem", msg)
        except OSError as e:
            QMessageBox.warning(self, "Erro ao enviar imagem", str(e))

    def _reset_art(self, kind: str) -> None:
        try:
            res = self.client.delete_category_art(self.cat_id, kind)
            self.art_changed = True
            preview = self.preview_grid if kind == "grid" else self.preview_banner
            btn = self.btn_g_reset if kind == "grid" else self.btn_b_reset
            btn.setVisible(False)
            if res and res.get("url"):
                data = self.client.get_bytes(res["url"], timeout=4.0)
                if data:
                    preview.set_pixmap_bytes(data)
                    return
            preview.set_pixmap(None)
        except TubeeError as e:
            QMessageBox.warning(self, "Erro ao remover imagem", str(e))

    def _save(self) -> None:
        payload = {
            "display_title": self.inp_title.text().strip(),
            "media_type": self.cmb_type.currentData() or "",
            "year": self.inp_year.text().strip(),
            "genres": self.inp_genres.text().strip(),
            "creator": self.inp_creator.text().strip(),
            "synopsis": self.inp_synopsis.toPlainText().strip(),
            "rating": round(float(self.spin_rating.value()), 1) if self.chk_rating.isChecked() else None,
            "status": self.cmb_status.currentData() or "",
        }
        try:
            self.client.save_category_meta(self.cat_id, payload)
            self.meta_saved = True
            self.accept()
        except TubeeError as e:
            msg = str(e)
            if e.status == 404 and msg.strip().lower() == "not found":
                msg = (
                    "O servidor do Tubee ainda está na versão antiga.\n\n"
                    "Rode './tubee atualizar' na pasta do Tubee para ativar capas, banners, metadados e MediaInfo."
                )
            QMessageBox.warning(self, "Erro ao salvar", msg)
