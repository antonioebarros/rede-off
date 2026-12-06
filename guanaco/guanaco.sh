#!/usr/bin/env bash
# guanaco.sh: inicia, para e gerencia o Guanaco + Ollama (Podman).
# Sem argumentos abre um menu; com argumentos roda direto (veja ./guanaco.sh ajuda).
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

NAME=guanaco
OLLAMA_NAME=guanaco-ollama
ENV_FILE=.env

if [ -t 1 ]; then
  B=$'\e[1m'; D=$'\e[2m'; G=$'\e[38;5;141m'; R=$'\e[38;5;203m'; Y=$'\e[38;5;221m'; Z=$'\e[0m'
else
  B=; D=; G=; R=; Y=; Z=
fi

say()  { printf '%s\n' "$*"; }
ok()   { printf '%s✓%s %s\n' "$G" "$Z" "$*"; }
warn() { printf '%s!%s %s\n' "$Y" "$Z" "$*"; }
err()  { printf '%s✗%s %s\n' "$R" "$Z" "$*" >&2; }
note() { printf '%s%s%s\n' "$D" "$*" "$Z"; }

ask_yn() {
  local a
  read -r -p "$1 [$2] " a
  a=${a:-$2}
  case ${a,,} in s|sim|y|yes) return 0 ;; *) return 1 ;; esac
}

need_podman() {
  command -v podman >/dev/null 2>&1 || { err "Podman não encontrado. Instale com: sudo apt install podman"; exit 1; }
}

ensure_network() {
  podman network inspect lab >/dev/null 2>&1 || podman network create lab >/dev/null 2>&1
}

compose() {
  if podman compose version >/dev/null 2>&1; then
    podman compose "$@"
  elif command -v podman-compose >/dev/null 2>&1; then
    podman-compose "$@"
  else
    err "Falta um provedor de compose. Instale com: sudo apt install podman-compose"
    return 1
  fi
}

env_get() {
  [ -f "$ENV_FILE" ] || return 0
  sed -n "s/^$1=//p" "$ENV_FILE" | tail -n1
}

env_set() {
  touch "$ENV_FILE"
  if grep -q "^$1=" "$ENV_FILE"; then
    local v=${2//\\/\\\\}; v=${v//&/\\&}; v=${v//|/\\|}
    sed -i "s|^$1=.*|$1=$v|" "$ENV_FILE"
  else
    printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
  fi
}

data_dir()   { local d; d=$(env_get GUANACO_DATA); echo "${d:-/media/andb/hd2/Dados/guanaco}"; }
ollama_dir() { local d; d=$(env_get OLLAMA_DATA);  echo "${d:-/media/andb/hd2/Dados/ollama}"; }
port()       { local p; p=$(env_get GUANACO_PORT); echo "${p:-8160}"; }
bind()       { local b; b=$(env_get GUANACO_BIND); echo "${b:-127.0.0.1}"; }

is_running() {
  [ "$(podman inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null)" = "true" ]
}

is_ollama_running() {
  [ "$(podman inspect -f '{{.State.Running}}' "$OLLAMA_NAME" 2>/dev/null)" = "true" ]
}

lan_ip() {
  local ip
  ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n1)
  [ -z "$ip" ] && ip=$(hostname -I 2>/dev/null | awk '{print $1}')
  echo "$ip"
}

show_address() {
  local p ip
  p=$(port); ip=$(lan_ip)
  say "  neste PC:   ${B}http://localhost:$p${Z}"
  say "  pelo lab:   ${B}http://guanaco.localhost:8080${Z}"
  say "  no celular: ${B}http://guanaco.lab${Z}  ${D}(via WireGuard)${Z}"
}

wait_ready() {
  local code
  for _ in $(seq 1 45); do
    is_running || { sleep 1; continue; }
    if command -v curl >/dev/null 2>&1; then
      code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:$(port)/" 2>/dev/null) || code=000
      [ "$code" != "000" ] && return 0
    else
      python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:$(port)/', timeout=2)" 2>/dev/null && return 0
    fi
    sleep 1
  done
  return 1
}

# ---------- comandos ----------

cmd_start() {
  need_podman
  local d_data d_ollama
  d_data=$(data_dir)
  d_ollama=$(ollama_dir)
  mkdir -p "$d_data" "$d_ollama" 2>/dev/null || true

  if is_running && is_ollama_running; then
    ok "Guanaco e Ollama já estão rodando."
    show_address
    return
  fi

  podman rm -f "$NAME" "$OLLAMA_NAME" >/dev/null 2>&1
  ensure_network
  say "Iniciando Guanaco e Ollama embutido..."
  if compose up -d; then
    if wait_ready; then
      ok "Guanaco e Ollama no ar!"
      show_address
    else
      warn "Os containers subiram, aguardando resposta..."
      show_address
    fi
  else
    err "Não foi possível iniciar. Verifique com: ./guanaco.sh logs"
    return 1
  fi
}

cmd_stop() {
  need_podman
  if is_running || is_ollama_running; then
    podman stop "$NAME" "$OLLAMA_NAME" >/dev/null 2>&1 && ok "Guanaco e Ollama parados."
  else
    note "Já estão parados."
  fi
}

cmd_restart() { cmd_stop; cmd_start; }

cmd_update() {
  need_podman
  podman rm -f "$NAME" >/dev/null 2>&1
  ensure_network
  say "Reconstruindo imagem do Guanaco..."
  if compose up -d --build; then
    ok "Guanaco atualizado e rodando."
    show_address
  else
    err "A atualização falhou."
    return 1
  fi
}

cmd_models() {
  need_podman
  if ! is_ollama_running; then
    err "O Ollama não está rodando. Inicie antes com: ./guanaco.sh start"
    return 1
  fi
  say "${B}Modelos instalados no HD:${Z}"
  podman exec -it "$OLLAMA_NAME" ollama list
}

cmd_pull() {
  need_podman
  if ! is_ollama_running; then
    say "Iniciando containers antes de baixar..."
    cmd_start || return 1
  fi

  local model="${1:-}"
  if [ -z "$model" ]; then
    echo
    say "${B}Escolha um modelo para baixar:${Z}"
    say "  1) llama3.2:1b     ${D}(1.3 GB - super leve, muito rápido)${Z}"
    say "  2) llama3.2:3b     ${D}(2.0 GB - excelente inteligência)${Z}"
    say "  3) qwen2.5:1.5b    ${D}(1.5 GB - ótimo para português e lógica)${Z}"
    say "  4) deepseek-r1:1.5b ${D}(1.1 GB - modelo de raciocínio passo a passo)${Z}"
    say "  5) outro modelo"
    read -r -p "> " op
    case $op in
      1) model="llama3.2:1b" ;;
      2) model="llama3.2:3b" ;;
      3) model="qwen2.5:1.5b" ;;
      4) model="deepseek-r1:1.5b" ;;
      5) read -r -p "Nome do modelo (ex: phi3:mini): " model ;;
      *) err "Opção inválida."; return 1 ;;
    esac
  fi

  [ -z "$model" ] && { err "Nenhum modelo informado."; return 1; }
  say "Baixando ${B}$model${Z} (os arquivos ficarão em $(ollama_dir))..."
  podman exec -it "$OLLAMA_NAME" ollama pull "$model" && ok "Modelo $model pronto para uso!"
}

cmd_rm() {
  need_podman
  if ! is_ollama_running; then
    err "O Ollama não está rodando. Inicie com: ./guanaco.sh start"
    return 1
  fi
  local model="${1:-}"
  if [ -z "$model" ]; then
    cmd_models
    read -r -p "Nome do modelo a remover: " model
  fi
  [ -z "$model" ] && { err "Nenhum modelo informado."; return 1; }
  podman exec -it "$OLLAMA_NAME" ollama rm "$model" && ok "Modelo $model removido."
}

cmd_status() {
  need_podman
  local dir_g dir_o
  dir_g=$(data_dir); dir_o=$(ollama_dir)
  echo
  if is_running; then ok "Guanaco rodando"; else note "Guanaco parado"; fi
  if is_ollama_running; then ok "Ollama rodando"; else note "Ollama parado"; fi
  echo
  show_address
  echo
  say "  dados do chat:    $dir_g ${D}($(du -sh "$dir_g" 2>/dev/null | cut -f1))${Z}"
  say "  modelos no HD:    $dir_o ${D}($(du -sh "$dir_o" 2>/dev/null | cut -f1))${Z}"
  if is_ollama_running; then
    echo
    say "${B}Modelos disponíveis:${Z}"
    podman exec -i "$OLLAMA_NAME" ollama list 2>/dev/null || true
  fi
}

cmd_logs() {
  need_podman
  local target="${1:-$NAME}"
  case $target in
    ollama) target="$OLLAMA_NAME" ;;
    *) target="$NAME" ;;
  esac
  say "Exibindo logs de $target (Ctrl+C para sair)..."
  podman logs -f --tail 50 "$target"
}

usage() {
  cat <<EOT
${B}guanaco.sh${Z}: gerencia Guanaco + Ollama embutido

  ./guanaco.sh              abre o menu interativo
  ./guanaco.sh start        inicia o Guanaco e o Ollama
  ./guanaco.sh stop         para ambos os containers
  ./guanaco.sh restart      reinicia
  ./guanaco.sh status       mostra status, portas, modelos e pastas
  ./guanaco.sh modelos      lista modelos instalados no HD
  ./guanaco.sh baixar [NOME] baixa um modelo (ex: llama3.2:1b)
  ./guanaco.sh remover NOME remove um modelo para liberar espaço
  ./guanaco.sh logs [ollama] visualiza registros
  ./guanaco.sh update       reconstrói a imagem do Guanaco
EOT
}

menu() {
  local o
  while :; do
    echo
    say "${B}guanaco${Z}${G}>_${Z} ${D}(com Ollama embutido)${Z}"
    if is_running && is_ollama_running; then
      ok "tudo rodando"
      show_address
    else
      note "parado ou parcial"
    fi
    echo
    say "  1) iniciar                 5) listar modelos instalados"
    say "  2) parar                   6) baixar modelo novo"
    say "  3) reiniciar               7) remover modelo"
    say "  4) status completo         8) ver logs"
    say "  u) atualizar Guanaco       0) sair"
    read -r -p "> " o
    case $o in
      1) cmd_start ;;
      2) cmd_stop ;;
      3) cmd_restart ;;
      4) cmd_status ;;
      5) cmd_models ;;
      6) cmd_pull ;;
      7) cmd_rm ;;
      8) cmd_logs ;;
      u|U) cmd_update ;;
      0|q|Q) return ;;
      *) ;;
    esac
  done
}

case "${1:-menu}" in
  menu)                       need_podman; menu ;;
  start|iniciar)              cmd_start ;;
  stop|parar)                 cmd_stop ;;
  restart|reiniciar)          cmd_restart ;;
  status)                     cmd_status ;;
  modelos|models|list)        cmd_models ;;
  baixar|pull|download)       shift; cmd_pull "$@" ;;
  remover|rm|delete)          shift; cmd_rm "$@" ;;
  logs)                       shift; cmd_logs "$@" ;;
  update|atualizar)           cmd_update ;;
  help|ajuda|-h|--help)       usage ;;
  *)                          usage; exit 1 ;;
esac
