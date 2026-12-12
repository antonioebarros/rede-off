#!/usr/bin/env bash
# Instala a Rádio Pirata Desktop (PySide6 + libmpv) para o seu usuário.
#
#   bash instalar-pirata.sh                  instala (precisa de internet SÓ nesta hora)
#   bash instalar-pirata.sh --atalho         atualiza só o atalho e ícone no menu
#   bash instalar-pirata.sh --guardar-pacotes  baixa wheels em desktop/wheels/
#   bash instalar-pirata.sh --padrao         atualiza o atalho e define o player padrão
#   bash instalar-pirata.sh --remover        remove o atalho e o venv local
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DADOS="$HOME/.local/share/radio-pirata"
VENV="$DADOS/venv"
MIME_TYPES=(audio/mpeg audio/mp4 audio/aac audio/flac audio/x-flac audio/ogg audio/opus audio/x-opus+ogg audio/wav audio/x-wav audio/vnd.wave audio/x-aiff audio/x-ms-wma audio/x-ape audio/x-matroska)
BIN="$HOME/.local/bin/radio-pirata"
USER_DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DESKTOP="$USER_DATA/applications/radio-pirata.desktop"
ICON_DIR="$USER_DATA/icons/hicolor/512x512/apps"
ICON_DEST="$ICON_DIR/radio-pirata.png"
ICON_SRC="$(dirname "$AQUI")/app/static/icons/icon-512.png"

diz()  { printf '%s\n' "$*"; }
erro() { printf '\n✘ %s\n' "$*" >&2; exit 1; }
passo() { printf '\n[%s] %s\n' "$1" "$2"; }

instalar_atalho() {
  mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$ICON_DIR"
  cat > "$BIN" <<EOF
#!/usr/bin/env bash
APP="$AQUI/app.py"
if [[ -f "\$APP" ]]; then
  exec "$VENV/bin/python" "\$APP" "\$@"
fi
exec "$VENV/bin/python" - "\$@" <<'PY'
import json, os, sys
from pathlib import Path

rel = Path("pirata") / "desktop" / "app.py"
cands = []
try:
    cfg = json.loads((Path.home() / ".config" / "internet-off" / "config.json").read_text(encoding="utf-8"))
    lab = Path(cfg.get("pasta_lab", ""))
    if lab:
        cands.append(lab.parent / rel)
except Exception:
    pass

mounts = []
try:
    for line in Path("/proc/mounts").read_text(encoding="utf-8", errors="replace").splitlines():
        p = line.split()
        if len(p) >= 2 and p[1] != "/" and not p[1].startswith(("/proc", "/sys", "/dev", "/snap", "/boot", "/run/user", "/var")):
            mounts.append(Path(p[1].replace("\\\\040", " ")))
except OSError:
    pass
for base in (Path("/media"), Path("/run/media"), Path("/mnt")):
    if base.is_dir():
        for f in base.iterdir():
            if f.is_dir():
                mounts.append(f)
                if base.name in ("media", "run"):
                    try:
                        mounts.extend(n for n in f.iterdir() if n.is_dir())
                    except OSError:
                        pass
mounts.append(Path.home())

for m in mounts:
    for sub in (Path("rede-off") / rel, Path("desenvolvimento") / "rede-off" / rel, rel):
        cands.append(m / sub)

for c in cands:
    if c.is_file():
        os.execv(sys.executable, [sys.executable, str(c), *sys.argv[1:]])

from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication(sys.argv)
QMessageBox.warning(None, "Rádio Pirata", "Não encontrei a pasta do Rádio Pirata no HD.\nSe o seu HD é criptografado, abra-o primeiro e tente novamente.")
sys.exit(1)
PY
EOF
  chmod +x "$BIN"

  if [[ -f "$ICON_SRC" ]]; then
    cp -f "$ICON_SRC" "$ICON_DEST"
  fi

  local mime_list
  printf -v mime_list '%s;' "${MIME_TYPES[@]}"
  cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Rádio Pirata
Comment=Toca músicas locais e da biblioteca da Rádio Pirata
Exec="$BIN" %F
Icon=$ICON_DEST
StartupWMClass=radio-pirata
Terminal=false
Categories=AudioVideo;Audio;Music;Player;
MimeType=$mime_list
EOF

  if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -f -t "$USER_DATA/icons/hicolor" 2>/dev/null || true
  fi
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q "$(dirname "$DESKTOP")" 2>/dev/null || true
  fi
}

if [[ "${1:-}" == "--remover" ]]; then
  rm -rf "$DADOS" "$BIN" "$DESKTOP" "$ICON_DEST"
  diz "✔ Rádio Pirata removida."
  exit 0
fi

if [[ "${1:-}" == "--padrao" ]]; then
  [[ -x "$VENV/bin/python" ]] || erro "Instale o aplicativo antes de definir o player padrão."
  command -v xdg-mime >/dev/null || erro "Falta xdg-mime (pacote xdg-utils)."
  instalar_atalho
  mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}"
  # A configuração XDG também funciona no Plasma sem o qtpaths legado.
  KDE_SESSION_VERSION= XDG_CURRENT_DESKTOP=X-Generic xdg-mime default "radio-pirata.desktop" "${MIME_TYPES[@]}"
  diz "✔ Rádio Pirata definido como player padrão para os formatos registrados."
  exit 0
fi

if [[ "${1:-}" == "--atalho" ]]; then
  instalar_atalho
  diz "✔ Atalho e ícone atualizados no menu iniciar!"
  exit 0
fi

command -v python3 >/dev/null || erro "python3 não encontrado."

passo 1/4 "Verificando libmpv2 no sistema"
if command -v dpkg >/dev/null 2>&1 && ! dpkg -s libmpv2 >/dev/null 2>&1; then
  erro "Falta a biblioteca nativa libmpv2. Instale com:
  sudo apt install -y libmpv2
e rode este script novamente."
fi
diz "  ✔ libmpv2 disponível."

passo 2/4 "Criando ambiente Python em $DADOS"
mkdir -p "$DADOS"
if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV" || erro "Falha ao criar venv (instale python3-venv)."
fi

if [[ "${1:-}" == "--guardar-pacotes" ]]; then
  mkdir -p "$AQUI/wheels"
  "$VENV/bin/python" -m pip download -q -d "$AQUI/wheels" -r "$AQUI/requirements.txt"
  diz "✔ Pacotes salvos em $AQUI/wheels"
  exit 0
fi

passo 3/4 "Instalando PySide6 e python-mpv"
if compgen -G "$AQUI/wheels/*.whl" >/dev/null; then
  "$VENV/bin/python" -m pip install -q --no-index --find-links "$AQUI/wheels" -r "$AQUI/requirements.txt"
else
  "$VENV/bin/python" -m pip install -q --upgrade pip >/dev/null 2>&1 || true
  "$VENV/bin/python" -m pip install -r "$AQUI/requirements.txt"
fi

"$VENV/bin/python" -c "import locale; locale.setlocale(locale.LC_NUMERIC, 'C'); import PySide6.QtWidgets, mpv" \
  || erro "Falha ao importar PySide6 ou mpv."
diz "  ✔ PySide6 e libmpv funcionando."

passo 4/4 "Criando comando e atalho no menu"
instalar_atalho

diz ""
diz "✔ Rádio Pirata instalada! Abra pelo menu de aplicativos ou rode: radio-pirata"
