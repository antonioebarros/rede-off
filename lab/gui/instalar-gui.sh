#!/usr/bin/env bash
# Instala a janela "internet_" para o seu usuário. Não usa sudo e não usa Flatpak.
#
#   bash instalar-gui.sh                  instala (precisa de internet SÓ nesta hora)
#   bash instalar-gui.sh --guardar-pacotes  baixa os pacotes para gui/wheels/ (para reinstalar sem internet)
#   bash instalar-gui.sh --remover        tira o app e o atalho (não mexe no lab nem no HD)
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PASTA_LAB="$(dirname "$AQUI")"
DADOS="$HOME/.local/share/internet-off"
VENV="$DADOS/venv"
BIN="$HOME/.local/bin/internet-off"
DESKTOP="$HOME/.local/share/applications/internet-off.desktop"
ICONE="$HOME/.local/share/icons/hicolor/scalable/apps/internet-off.svg"
CONFIG="$HOME/.config/internet-off/config.json"

diz()  { printf '%s\n' "$*"; }
erro() { printf '\n✘ %s\n' "$*" >&2; exit 1; }
passo() { printf '\n[%s] %s\n' "$1" "$2"; }

if [[ "${1:-}" == "--remover" ]]; then
  rm -rf "$DADOS" "$BIN" "$DESKTOP" "$ICONE" "$HOME/.config/internet-off"
  diz "✔ Removido. O lab e os seus arquivos no HD não foram tocados."
  exit 0
fi

[[ -f "$PASTA_LAB/lab" ]] || erro "Não achei o arquivo 'lab' em $PASTA_LAB. Rode este script de dentro de lab/gui."
command -v python3 >/dev/null || erro "Não encontrei o python3."

passo 1/4 "Ambiente do Python (fica só na sua pasta pessoal)"
mkdir -p "$DADOS"
if [[ ! -x "$VENV/bin/python" ]]; then
  if ! python3 -m venv "$VENV"; then
    rm -rf "$VENV"
    if [[ -f /etc/debian_version ]]; then
      erro "Não consegui criar o ambiente do Python. No Debian/Ubuntu falta um pacote. Rode:
  sudo apt install python3-venv
e depois este script de novo."
    fi
    erro "Não consegui criar o ambiente do Python."
  fi
fi
diz "  Python: $("$VENV/bin/python" --version)"

if [[ "${1:-}" == "--guardar-pacotes" ]]; then
  mkdir -p "$AQUI/wheels"
  "$VENV/bin/python" -m pip download -q -d "$AQUI/wheels" -r "$AQUI/requirements.txt" \
    || erro "Não consegui baixar os pacotes (sem internet?)."
  diz "✔ Pacotes guardados em $AQUI/wheels (agora dá para instalar sem internet)."
  exit 0
fi

passo 2/4 "Pacotes (PySide6 e segno)"
if compgen -G "$AQUI/wheels/*.whl" >/dev/null; then
  diz "  Usando os pacotes guardados em wheels/ (sem internet)."
  "$VENV/bin/python" -m pip install -q --no-index --find-links "$AQUI/wheels" -r "$AQUI/requirements.txt" \
    || erro "Os pacotes de wheels/ não serviram. Apague a pasta wheels/ e rode de novo com internet."
else
  diz "  Baixando (precisa de internet, só desta vez)..."
  "$VENV/bin/python" -m pip install -q --upgrade pip >/dev/null 2>&1 || true
  "$VENV/bin/python" -m pip install -r "$AQUI/requirements.txt" \
    || erro "Não consegui instalar os pacotes.
  Se a mensagem acima disser que não achou uma versão compatível, o seu Python
  ($("$VENV/bin/python" --version)) pode ser novo demais para o PySide6. Me mande o texto acima."
fi
"$VENV/bin/python" -c "import PySide6.QtWidgets, segno" \
  || erro "Instalou, mas o PySide6 não abre. Me mande a mensagem acima."
diz "  ✔ PySide6 e segno funcionando."

# Debian/Ubuntu: bibliotecas que o Qt precisa para abrir a janela (faltando, ela não abre em X11).
if command -v dpkg >/dev/null 2>&1; then
  faltam=()
  for pacote in libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1 libdbus-1-3 libfontconfig1; do
    dpkg -s "$pacote" >/dev/null 2>&1 || faltam+=("$pacote")
  done
  if ((${#faltam[@]})); then
    diz ""
    diz "! Podem faltar bibliotecas para a janela abrir. Recomendo rodar:"
    diz "    sudo apt install ${faltam[*]}"
  fi
fi

passo 3/4 "Guardar onde o lab mora"
mkdir -p "$(dirname "$CONFIG")"
"$VENV/bin/python" - "$CONFIG" "$PASTA_LAB" <<'PY'
import json, sys
try:
    dados = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    dados = {}
dados["pasta_lab"] = sys.argv[2]     # mantém as preferências já guardadas
open(sys.argv[1], "w", encoding="utf-8").write(json.dumps(dados, indent=2) + "\n")
PY
diz "  $PASTA_LAB"

passo 4/4 "Atalho no menu de aplicativos"
cp "$AQUI/launcher.py" "$DADOS/launcher.py"
mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICONE")"
cat > "$BIN" <<EOF
#!/usr/bin/env bash
exec "$VENV/bin/python" "$DADOS/launcher.py" "\$@"
EOF
chmod +x "$BIN"
cat > "$ICONE" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#171a1d"/><path d="M18 45h28" stroke="#56d28b" stroke-width="7" stroke-linecap="round"/></svg>
SVG
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=internet_
Comment=A central da sua internet off
Exec=$BIN
Icon=internet-off
Terminal=false
Categories=Utility;Network;
StartupWMClass=internet-off
EOF
command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

diz ""
diz "✔ Pronto. Procure por \"internet_\" no menu de aplicativos, ou rode:  $BIN"
diz "  Se o HD estiver fechado, a janela espera você abri-lo."
