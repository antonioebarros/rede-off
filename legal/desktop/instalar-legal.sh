#!/usr/bin/env bash
# Instala o leitor e o atalho local, sem modificar os leitores padrão do sistema.
set -euo pipefail

origem=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
dados="${XDG_DATA_HOME:-$HOME/.local/share}/legal-desktop"
atalho="$HOME/.local/bin/legal-desktop"
menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications/legal-desktop.desktop"

mkdir -p "$dados/app" "$(dirname "$atalho")" "$(dirname "$menu")"
if [[ ! -x "$dados/venv/bin/python" ]]; then
    python3 -m venv "$dados/venv"
fi
"$dados/venv/bin/python" -m pip install --disable-pip-version-check -r "$origem/requirements.txt"
"$dados/venv/bin/python" -c 'import PySide6.QtWidgets; import pypdfium2'
for arquivo in app.py api_client.py main_window.py epub.py readers.py book_theme.py; do
    install -m 644 "$origem/$arquivo" "$dados/app/$arquivo"
done
install -m 644 "$origem/../../desktop/fosforo.py" "$dados/app/fosforo.py"
install -m 644 "$origem/../icone.png" "$dados/app/icone.png"

{
    printf '#!/usr/bin/env bash\n'
    printf 'export LEGAL_DESKTOP_SERVICE_ENV=%q\n' "$origem/../.env"
    printf 'exec %q %q "$@"\n' "$dados/venv/bin/python" "$dados/app/app.py"
} > "$atalho"
chmod 755 "$atalho"
cat > "$menu" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Lêgal
Comment=Biblioteca e leitor de EPUB e PDF
Exec="$atalho" %f
Icon=$dados/app/icone.png
StartupWMClass=legal-desktop
Terminal=false
Categories=Office;Viewer;
MimeType=application/epub+zip;application/pdf;
DESKTOP
if command -v update-desktop-database >/dev/null; then
    update-desktop-database "$(dirname "$menu")"
fi
printf 'Lêgal Desktop instalado. Abra o Lêgal pelo menu de aplicativos.\n'
