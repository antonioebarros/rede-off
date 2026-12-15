"""Tela Configurações: preferências do app (não mexem no lab)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFrame, QLabel, QMessageBox, QVBoxLayout, QWidget

from .. import config as cfg
from .. import tema

VERSAO = "0.9"


def _desc(texto):
    r = QLabel(texto)
    r.setWordWrap(True)
    r.setStyleSheet(f"color: {tema.MUDO}; font-size: 12px; margin-left: 28px; margin-bottom: 8px;")
    return r


class TelaConfiguracoes(QWidget):
    def __init__(self, config, tem_bandeja, pasta_lab):
        super().__init__()
        self.config = config
        self.tem_bandeja = tem_bandeja

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(24, 12, 12, 12)
        raiz.setSpacing(2)
        raiz.addWidget(tema.titulo("Configurações"))

        raiz.addSpacing(12)
        titulo = QLabel("Janela")
        titulo.setStyleSheet("font-size: 16px; font-weight: 600; margin-bottom: 6px;")
        raiz.addWidget(titulo)

        self.cx_fechar = QCheckBox("Ficar na bandeja quando eu fechar a janela")
        self.cx_fechar.setChecked(bool(config.get("fechar_para_bandeja")))
        self.cx_fechar.toggled.connect(lambda v: config.set("fechar_para_bandeja", v))
        raiz.addWidget(self.cx_fechar)
        raiz.addWidget(_desc("Desligado, fechar a janela encerra o app. Só vale se o seu sistema tiver bandeja."))

        self.cx_min = QCheckBox("Abrir só na bandeja, sem mostrar a janela")
        self.cx_min.setChecked(bool(config.get("iniciar_minimizado")))
        self.cx_min.toggled.connect(lambda v: config.set("iniciar_minimizado", v))
        raiz.addWidget(self.cx_min)
        raiz.addWidget(_desc("Para abrir a janela, clique no ícone da bandeja."))

        if not tem_bandeja:
            for cx in (self.cx_fechar, self.cx_min):
                cx.setEnabled(False)
            aviso = QLabel("Este ambiente gráfico não tem bandeja do sistema, então essas duas opções não têm efeito aqui.")
            aviso.setWordWrap(True)
            aviso.setStyleSheet(f"color: {tema.AMARELO}; margin-bottom: 8px;")
            raiz.addWidget(aviso)

        t2 = QLabel("Ao ligar o computador")
        t2.setStyleSheet("font-size: 16px; font-weight: 600; margin-top: 10px; margin-bottom: 6px;")
        raiz.addWidget(t2)

        self.cx_auto = QCheckBox("Abrir o internet_ junto com o computador")
        self.cx_auto.setChecked(cfg.autostart_ativo())
        self.cx_auto.toggled.connect(self._autostart)
        raiz.addWidget(self.cx_auto)
        raiz.addWidget(_desc(
            "Se o HD criptografado ainda estiver fechado, uma janelinha espera você abri-lo e continua sozinha."))
        if not cfg.autostart_possivel():
            self.cx_auto.setEnabled(False)
            raiz.addWidget(_desc("Indisponível: o atalho do app não foi instalado (rode o instalar-gui.sh)."))

        self.cx_ligar = QCheckBox("Ligar os serviços quando o app abrir")
        self.cx_ligar.setChecked(bool(config.get("ligar_ao_abrir")))
        self.cx_ligar.toggled.connect(lambda v: config.set("ligar_ao_abrir", v))
        raiz.addWidget(self.cx_ligar)
        raiz.addWidget(_desc(
            "Só liga o que estiver desligado, e nunca liga nada se a VPN ainda não foi criada. "
            "Mesmo assim, nada sobe sozinho antes de você abrir o HD."))

        t3 = QLabel("Sobre")
        t3.setStyleSheet("font-size: 16px; font-weight: 600; margin-top: 10px; margin-bottom: 6px;")
        raiz.addWidget(t3)
        caixa = QFrame()
        caixa.setObjectName("caixa")
        cl = QVBoxLayout(caixa)
        cl.setContentsMargins(16, 12, 16, 12)
        for linha in (
            f"internet_  versão {VERSAO}",
            f"Pasta do lab:  {pasta_lab}",
            f"Preferências guardadas em:  {cfg.CAMINHO}",
            f"Bandeja do sistema:  {'disponível' if tem_bandeja else 'não disponível neste ambiente'}",
        ):
            r = QLabel(linha)
            r.setWordWrap(True)
            r.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            r.setStyleSheet(f"color: {tema.MUDO};")
            cl.addWidget(r)
        raiz.addWidget(caixa)
        raiz.addStretch(1)

    def _autostart(self, ativar):
        try:
            cfg.definir_autostart(ativar)
        except OSError as e:
            QMessageBox.warning(self, "Configurações", f"Não consegui mudar isto: {e}")
            self.cx_auto.blockSignals(True)
            self.cx_auto.setChecked(cfg.autostart_ativo())
            self.cx_auto.blockSignals(False)
