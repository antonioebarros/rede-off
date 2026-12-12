#!/usr/bin/env bash
# Comandos locais do Wiki. A central lab gerencia os containers.
set -eu
cd "$(dirname "$(readlink -f "$0")")"

case "${1:-}" in
  up|start|ligar) exec ../lab/lab up wiki ;;
  down|stop|parar) exec ../lab/lab down wiki ;;
  restart|reiniciar)
    python3 ../lab/wiki_acervo.py verificar
    exec ../lab/lab restart wiki
    ;;
  logs|log) exec ../lab/lab logs wiki ;;
  acervo) exec python3 ../lab/wiki_acervo.py acervo ;;
  pasta)
    pasta=$(python3 ../lab/wiki_acervo.py pasta)
    printf 'Pasta dos arquivos ZIM: %s\n' "$pasta"
    if command -v xdg-open >/dev/null && [ -n "${DISPLAY:-${WAYLAND_DISPLAY:-}}" ]; then
      exec xdg-open "$pasta"
    fi
    ;;
  update|atualizar) exec ../lab/lab up --build --no-cache wiki ;;
  *)
    printf '%s\n' 'wiki_ — Wikipédia offline' 'Uso: ./wiki.sh [up|down|restart|logs|pasta|acervo|update]'
    ;;
esac
