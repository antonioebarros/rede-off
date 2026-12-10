"""Porta de entrada do atalho do menu. Mora em ~/.local/share/internet-off/ (no disco do
computador, não no HD) para funcionar mesmo com o HD criptografado fechado.

Se o HD estiver fechado, mostra uma janela simples pedindo para abri-lo e fica esperando.
Quando o caminho conhecido reaparece, abre o app. Outro caminho exige confirmação.
"""
import json
import os
import sys
from pathlib import Path

CONFIG = Path.home() / ".config" / "internet-off" / "config.json"

_IGNORAR_PREFIXOS = (
    "/proc", "/sys", "/dev", "/snap", "/boot",
    "/run/lock", "/run/user", "/run/credentials", "/var",
)
_FS_VIRTUAIS = {
    "proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "cgroup", "cgroup2",
    "pstore", "securityfs", "debugfs", "tracefs", "configfs", "fusectl",
    "hugetlbfs", "mqueue", "binfmt_misc", "autofs", "efivarfs", "bpf",
    "overlay", "squashfs", "nsfs", "ramfs", "rpc_pipefs",
}


def pasta_lab():
    try:
        return Path(json.loads(CONFIG.read_text(encoding="utf-8"))["pasta_lab"])
    except (OSError, TypeError, ValueError, KeyError):
        return None


def identidade_volume(pasta: Path) -> int | None:
    try:
        return os.statvfs(pasta).f_fsid
    except OSError:
        return None


def salvar_pasta_lab(pasta: Path, config: Path):
    pasta = pasta.resolve()
    volume = identidade_volume(pasta)
    if volume is None:
        raise OSError("Volume do lab indisponível.")
    try:
        dados = json.loads(config.read_text(encoding="utf-8"))
        if not isinstance(dados, dict):
            dados = {}
    except (OSError, ValueError):
        dados = {}
    dados["pasta_lab"] = str(pasta)
    config.parent.mkdir(parents=True, exist_ok=True)
    dados["volume_lab"] = volume
    tmp = config.with_name(config.name + ".tmp")
    tmp.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, config)


def pronto(pasta):
    return bool(pasta) and (pasta / "lab").is_file() and (pasta / "gui" / "internet_off").is_dir()


def _pontos_de_montagem() -> list[Path]:
    pontos: list[Path] = []
    vistos: set[Path] = set()

    def _add(p: Path):
        if p not in vistos and p.is_dir():
            vistos.add(p)
            pontos.append(p)

    try:
        linhas = Path("/proc/mounts").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        linhas = []

    for linha in linhas:
        partes = linha.split()
        if len(partes) < 3:
            continue
        mp_str = partes[1].replace("\\040", " ").replace("\\011", "\t")
        fstype = partes[2]
        if mp_str == "/" or fstype in _FS_VIRTUAIS:
            continue
        if any(mp_str == pref or mp_str.startswith(pref + "/") for pref in _IGNORAR_PREFIXOS):
            continue
        _add(Path(mp_str))

    for base in (Path("/media"), Path("/run/media"), Path("/mnt")):
        if not base.is_dir():
            continue
        try:
            for filho in base.iterdir():
                if not filho.is_dir():
                    continue
                _add(filho)
                if base.name == "media" or base.name == "run":
                    try:
                        for neto in filho.iterdir():
                            if neto.is_dir():
                                _add(neto)
                    except OSError:
                        pass
        except OSError:
            pass

    _add(Path.home())
    return pontos


def procurar_lab(pasta_antiga: Path | None = None) -> Path | None:
    subcaminhos: list[Path] = [
        Path("rede-off") / "lab",
        Path("desenvolvimento") / "rede-off" / "lab",
        Path("lab"),
    ]
    if pasta_antiga:
        partes = pasta_antiga.parts
        for i in range(1, len(partes)):
            sufixo = Path(*partes[i:])
            if sufixo not in subcaminhos:
                subcaminhos.append(sufixo)

    for mp in _pontos_de_montagem():
        for sub in subcaminhos:
            candidata = mp / sub
            if pronto(candidata):
                return candidata
    return None


def resolver_lab() -> Path | None:
    pasta = pasta_lab()
    if not pronto(pasta):
        return None
    try:
        volume = json.loads(CONFIG.read_text(encoding="utf-8"))["volume_lab"]
    except (OSError, TypeError, ValueError, KeyError):
        return None
    if type(volume) is int and pasta == pasta.resolve() and identidade_volume(pasta) == volume:
        return pasta
    return None


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import (
        QApplication, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
        QVBoxLayout, QWidget,
    )

    app = QApplication(sys.argv)
    pasta = resolver_lab()

    if not pronto(pasta):
        ultima = pasta_lab()
        sugerida = procurar_lab(ultima)
        w = QWidget()
        w.setWindowTitle("internet_")
        w.setStyleSheet("background:#0f1113; color:#e8e9eb; font-size:14px;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 24, 28, 24)
        titulo = QLabel("internet<span style='color:#56d28b'>_</span>")
        titulo.setStyleSheet("font-size:24px; font-weight:600; font-family:monospace;")
        msg = QLabel(
            "Abra o HD ou confirme onde está a cópia da Rede Off.\n\n"
            "Se o seu HD é criptografado, abra-o agora (digite a senha dele).\n"
            "Se o disco montar em outro caminho, confirme a nova pasta antes de abrir o lab."
            + (f"\n\nÚltimo caminho conhecido:\n{ultima}" if ultima else
               "\n\nVocê também pode escolher a pasta manualmente abaixo.")
        )
        msg.setWordWrap(True)

        botoes = QHBoxLayout()
        escolher = QPushButton("Escolher pasta…")
        sair = QPushButton("Fechar")

        def ao_escolher():
            inicio = str(sugerida or (ultima.parent if ultima else Path("/media")))
            if not Path(inicio).exists():
                inicio = str(Path.home())
            sel = QFileDialog.getExistingDirectory(w, "Escolher a pasta lab (rede-off/lab)", inicio)
            if not sel:
                return
            p = Path(sel)
            for cand in (p, p / "lab", p / "rede-off" / "lab"):
                if pronto(cand):
                    cand = cand.resolve()
                    resposta = QMessageBox.question(
                        w, "Confirmar pasta do lab",
                        f"O aplicativo vai executar o código Python desta pasta:\n\n{cand}\n\nVocê confia nesta cópia?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if resposta == QMessageBox.StandardButton.Yes:
                        try:
                            salvar_pasta_lab(cand, CONFIG)
                        except OSError as exc:
                            QMessageBox.warning(w, "internet_", str(exc))
                        else:
                            app.quit()
                    return
            QMessageBox.warning(
                w, "internet_",
                "Essa pasta não parece ser a pasta do lab.\n"
                "Escolha a pasta 'lab' (ou a pasta 'rede-off' que contém ela)."
            )

        escolher.clicked.connect(ao_escolher)
        sair.clicked.connect(app.quit)
        botoes.addWidget(escolher)
        botoes.addWidget(sair)

        lay.addWidget(titulo)
        lay.addWidget(msg)
        lay.addLayout(botoes)
        w.resize(460, 320)
        w.show()

        def conferir():
            if resolver_lab():
                app.quit()          # o HD apareceu: sai desta espera

        timer = QTimer()
        timer.timeout.connect(conferir)
        timer.start(2000)
        app.exec()
        timer.stop()
        w.hide()
        pasta = resolver_lab()
        if not pronto(pasta):       # a pessoa fechou a janela sem o HD abrir
            sys.exit(0)

    abrir(app, pasta)


def abrir(app, pasta):
    sys.path.insert(0, str(pasta / "gui"))
    from internet_off.app import preparar_app, rodar
    preparar_app(app)
    sys.exit(rodar(app, pasta))


if __name__ == "__main__":
    main()
