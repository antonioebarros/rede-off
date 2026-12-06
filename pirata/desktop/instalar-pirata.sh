#!/usr/bin/env bash
# Instala a Rádio Pirata Desktop (PySide6 + libmpv) para o seu usuário.
#
#   bash instalar-pirata.sh                  instala (precisa de internet SÓ nesta hora)
#   bash instalar-pirata.sh --atalho         atualiza só o atalho e ícone no menu
#   bash instalar-pirata.sh --guardar-pacotes  baixa wheels em desktop/wheels/
#   bash instalar-pirata.sh --remover        remove o atalho e o venv local
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DADOS="$HOME/.local/share/radio-pirata"
VENV="$DADOS/venv"
BIN="$HOME/.local/bin/radio-pirata"
DESKTOP="$HOME/.local/share/applications/radio-pirata.desktop"
ICON_DIR="$HOME/.local/share/icons/hicolor/512x512/apps"
ICON_DEST="$ICON_DIR/radio-pirata.png"
ICON_SRC="$(dirname "$AQUI")/app/static/icons/icon-512.png"

diz()  { printf '%s\n' "$*"; }
erro() { printf '\n✘ %s\n' "$*" >&2; exit 1; }
passo() { printf '\n[%s] %s\n' "$1" "$2"; }

instalar_atalho() {
  mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$ICON_DIR"
  cat > "$BIN" <<EOF
#!/usr/bin/env bash
exec "$VENV/bin/python" "$AQUI/app.py" "\$@"
EOF
  chmod +x "$BIN"

  if [[ -f "$ICON_SRC" ]]; then
    cp -f "$ICON_SRC" "$ICON_DEST"
  fi

  cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Rádio Pirata
Comment=Player de música nativo com libmpv (Rede Off)
Exec=$BIN
Icon=$ICON_DEST
StartupWMClass=radio-pirata
Terminal=false
Categories=AudioVideo;Audio;Music;Player;
EOF

  if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
  fi
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q "$HOME/.local/share/applications" 2>/dev/null || true
  fi
}

if [[ "${1:-}" == "--remover" ]]; then
  rm -rf "$DADOS" "$BIN" "$DESKTOP" "$ICON_DEST"
  diz "✔ Rádio Pirata removida."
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
