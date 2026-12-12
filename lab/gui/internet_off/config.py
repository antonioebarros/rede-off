"""Preferências do app (não do lab): ~/.config/internet-off/config.json + iniciar com o sistema."""
import json
import os
from pathlib import Path

CAMINHO = Path.home() / ".config" / "internet-off" / "config.json"
PADRAO = {
    "iniciar_minimizado": False,   # abre só na bandeja, sem mostrar a janela
    "fechar_para_bandeja": True,   # fechar a janela esconde em vez de encerrar
    "ligar_ao_abrir": False,       # liga os serviços quando o app abre
}

AUTOSTART = Path.home() / ".config" / "autostart" / "internet-off.desktop"
ATALHO = Path.home() / ".local" / "bin" / "internet-off"


class Config:
    def __init__(self, caminho: Path = CAMINHO):
        self.caminho = caminho
        self.dados = {}
        self.carregar()

    def carregar(self):
        try:
            d = json.loads(self.caminho.read_text(encoding="utf-8"))
            self.dados = d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            self.dados = {}

    def get(self, chave):
        return self.dados.get(chave, PADRAO.get(chave))

    def set(self, chave, valor):
        self.carregar()                      # não pisa em chaves gravadas por outro (ex.: pasta_lab)
        self.dados[chave] = valor
        self.salvar()

    def salvar(self):
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.caminho.with_name(self.caminho.name + ".tmp")
        tmp.write_text(json.dumps(self.dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.caminho)


# ---------- abrir junto com o computador (padrão XDG: vale no KDE, GNOME, etc.) ----------
def autostart_possivel() -> bool:
    return ATALHO.exists()


def autostart_ativo() -> bool:
    return AUTOSTART.exists()


def definir_autostart(ativar: bool):
    if ativar:
        AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
        AUTOSTART.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=internet_\n"
            "Comment=A central da sua internet off\n"
            f"Exec={ATALHO}\n"
            "Icon=internet-off-grafite\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )
    else:
        AUTOSTART.unlink(missing_ok=True)
