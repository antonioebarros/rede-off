#!/usr/bin/env bash
# teletransporte.sh: gerencia o serviço Teletransporte
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

NAME=teletransporte
ENV_FILE=.env

if [ -t 1 ]; then
  B=$'\e[1m'; D=$'\e[2m'; G=$'\e[38;5;78m'; R=$'\e[38;5;203m'; Z=$'\e[0m'
else
  B=; D=; G=; R=; Z=
fi

say()  { printf '%s\n' "$*"; }
ok()   { printf '%s✓%s %s\n' "$G" "$Z" "$*"; }
err()  { printf '%s✗%s %s\n' "$R" "$Z" "$*" >&2; }
note() { printf '%s%s%s\n' "$D" "$*" "$Z"; }

get_dir() {
  local d=""
  if [ -f "$ENV_FILE" ]; then
    d=$(grep -E '^[[:space:]]*TELETRANSPORTE_DIR=' "$ENV_FILE" | head -n1 | cut -d= -f2-)
    d=${d//\"/}
    d=${d//\'/}
  fi
  printf '%s' "${d:-/media/andb/hd2/Dados/teletransporte}"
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
  say "${B}Iniciando Teletransporte...${Z}"
  $COMPOSE up -d --build
  ok "Teletransporte no ar em http://localhost:8130 ou http://teletransporte.lab"
}

cmd_down() {
  [ -z "$COMPOSE" ] && { err "Nem podman nem docker foram encontrados."; exit 1; }
  say "${B}Parando Teletransporte...${Z}"
  $COMPOSE down
  ok "Teletransporte parado."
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
  say "Pasta de arquivos recebidos: ${B}$d${Z}"
  if command -v xdg-open >/dev/null 2>&1 && [ -n "${DISPLAY:-${WAYLAND_DISPLAY:-}}" ]; then
    mkdir -p "$d"
    xdg-open "$d" >/dev/null 2>&1 &
  fi
}

cmd_limpar() {
  local d
  d=$(get_dir)
  say "Limpando arquivos recebidos em $d..."
  if [ -d "$d" ]; then
    rm -rf "$d"/*
    ok "Arquivos recebidos apagados."
  fi
  if [ -f data/teletransporte.db ]; then
    rm -f data/teletransporte.db
    ok "Histórico de textos apagado."
  fi
}

cmd_update() {
  [ -z "$COMPOSE" ] && { err "Nem podman nem docker foram encontrados."; exit 1; }
  say "${B}Reconstruindo Teletransporte...${Z}"
  $COMPOSE build --no-cache
  $COMPOSE up -d
  ok "Teletransporte atualizado."
}

case "${1:-}" in
  up|start|ligar) cmd_up ;;
  down|stop|parar) cmd_down ;;
  restart|reiniciar) cmd_restart ;;
  logs|log) cmd_logs ;;
  pasta) cmd_pasta ;;
  limpar) cmd_limpar ;;
  update|atualizar) cmd_update ;;
  *)
    say "${B}Teletransporte — Transferência rápida e privada${Z}"
    say "Uso: ./teletransporte.sh [up|down|restart|logs|pasta|limpar|update]"
    ;;
esac
