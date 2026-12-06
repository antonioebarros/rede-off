#!/usr/bin/env bash
# wiki.sh: gerencia o serviço da Wikipédia offline
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

NAME=wiki
ENV_FILE=.env

if [ -t 1 ]; then
  B=$'\e[1m'; D=$'\e[2m'; G=$'\e[38;5;78m'; R=$'\e[38;5;203m'; Z=$'\e[0m'
else
  B=; D=; G=; R=; Z=
fi

say()  { printf '%s\n' "$*"; }
ok()   { printf '%s✓%s %s\n' "$G" "$Z" "$*"; }
err()  { printf '%s✗%s %s\n' "$R" "$Z" "$*" >&2; }

get_dir() {
  local d=""
  if [ -f "$ENV_FILE" ]; then
    d=$(grep -E '^[[:space:]]*WIKI_DIR=' "$ENV_FILE" | head -n1 | cut -d= -f2-)
    d=${d//\"/}
    d=${d//\'/}
  fi
  printf '%s' "${d:-/media/andb/hd2/Dados/wikipedia}"
}

COMPOSE=""
if command -v podman >/dev/null 2>&1; then
  if podman compose version >/dev/null 2>&1; then
    COMPOSE="podman compose"
  elif command -v podman-compose >/dev/null 2>&1; then
    COMPOSE="podman-compose"
  fi
elif command -v docker >/dev/null 2>&1; then
  if docker compose version >/dev/null 2>&1; then
    COMPOSE="docker compose"
  elif command -v docker-compose >/dev/null 2>&1; then
    COMPOSE="docker-compose"
  fi
fi

cmd_up() {
  [ -z "$COMPOSE" ] && { err "Nem podman nem docker foram encontrados."; exit 1; }
  say "${B}Iniciando wiki_...${Z}"
  $COMPOSE up -d --build
  ok "wiki_ no ar em http://localhost:8140 ou http://wiki.lab"
}

cmd_down() {
  [ -z "$COMPOSE" ] && { err "Nem podman nem docker foram encontrados."; exit 1; }
  say "${B}Parando wiki_...${Z}"
  $COMPOSE down
  ok "wiki_ parado."
}

cmd_restart() {
  cmd_down
  cmd_up
}

cmd_logs() {
  [ -z "$COMPOSE" ] && { err "Nem podman nem docker foram encontrados."; exit 1; }
  $COMPOSE logs -f
}

cmd_pasta() {
  local d
  d=$(get_dir)
  say "Pasta dos arquivos ZIM: ${B}$d${Z}"
  if command -v xdg-open >/dev/null 2>&1 && [ -n "${DISPLAY:-${WAYLAND_DISPLAY:-}}" ]; then
    mkdir -p "$d"
    xdg-open "$d" >/dev/null 2>&1 &
  fi
}

cmd_update() {
  [ -z "$COMPOSE" ] && { err "Nem podman nem docker foram encontrados."; exit 1; }
  say "${B}Reconstruindo wiki_...${Z}"
  $COMPOSE build --no-cache
  $COMPOSE up -d
  ok "wiki_ atualizado."
}

case "${1:-}" in
  up|start|ligar) cmd_up ;;
  down|stop|parar) cmd_down ;;
  restart|reiniciar) cmd_restart ;;
  logs|log) cmd_logs ;;
  pasta) cmd_pasta ;;
  update|atualizar) cmd_update ;;
  *)
    say "${B}wiki_ — Wikipédia offline${Z}"
    say "Uso: ./wiki.sh [up|down|restart|logs|pasta|update]"
    ;;
esac
