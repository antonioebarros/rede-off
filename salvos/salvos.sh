#!/usr/bin/env bash
# salvos.sh: inicia, para e gerencia o Salvos (Podman).
# Sem argumentos abre um menu; com argumentos roda direto (veja ./salvos.sh ajuda).
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

NAME=salvos
ENV_FILE=.env

if [ -t 1 ]; then
  B=$'\e[1m'; D=$'\e[2m'; G=$'\e[38;5;141m'; R=$'\e[38;5;203m'; Z=$'\e[0m'
else
  B=; D=; G=; R=; Z=
fi

say()  { printf '%s\n' "$*"; }
ok()   { printf '%s✓%s %s\n' "$G" "$Z" "$*"; }
err()  { printf '%s✗%s %s\n' "$R" "$Z" "$*" >&2; }
note() { printf '%s%s%s\n' "$D" "$*" "$Z"; }

ask_yn() {  # ask_yn "pergunta" s|n  -> sucesso se a resposta for sim
  local a
  read -r -p "$1 [$2] " a
  a=${a:-$2}
  case ${a,,} in s|sim|y|yes) return 0 ;; *) return 1 ;; esac
}

need_podman() {
  command -v podman >/dev/null 2>&1 || { err "Podman não encontrado. Instale com: sudo apt install podman"; exit 1; }
}

# Rede compartilhada com os outros serviços e com a central (./lab). Cria se não existir.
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

# ---------- configuração (.env) ----------

env_get() {  # env_get CHAVE
  [ -f "$ENV_FILE" ] || return 0
  sed -n "s/^$1=//p" "$ENV_FILE" | tail -n1
}

env_set() {  # env_set CHAVE VALOR
  touch "$ENV_FILE"
  if grep -q "^$1=" "$ENV_FILE"; then
    local v=${2//\\/\\\\}; v=${v//&/\\&}; v=${v//|/\\|}
    sed -i "s|^$1=.*|$1=$v|" "$ENV_FILE"
  else
    printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
  fi
}

data_dir() { env_get SALVOS_DATA; }
port() { local p; p=$(env_get SALVOS_PORT); echo "${p:-8110}"; }
bind() { local b; b=$(env_get SALVOS_BIND); echo "${b:-127.0.0.1}"; }

is_running() {
  [ "$(podman inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null)" = "true" ]
}

port_busy() {  # há algo escutando nessa porta?
  if command -v ss >/dev/null 2>&1; then
    ss -ltnH "sport = :$1" 2>/dev/null | grep -q .
  else
    (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
  fi
}

# IP do PC na rede local (o que o celular enxerga)
lan_ip() {
  local ip c
  ip=$(env_get SALVOS_HOST)
  if [ -z "$ip" ]; then
    ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n1)
  fi
  if [ -z "$ip" ]; then
    for c in $(hostname -I 2>/dev/null); do
      case $c in 192.168.*) ip=$c; break ;; esac
    done
  fi
  [ -z "$ip" ] && ip=$(hostname -I 2>/dev/null | awk '{print $1}')
  echo "$ip"
}

show_address() {
  local p ip
  p=$(port); ip=$(lan_ip)
  say "  neste PC:   ${B}http://localhost:$p${Z}"
  if [ "$(bind)" = "0.0.0.0" ] && [ -n "$ip" ]; then
    say "  no celular: ${B}http://$ip:$p${Z}  ${D}(mesmo Wi-Fi)${Z}"
  else
    note "  só este PC abre o Salvos (para o celular: ./salvos.sh setup)"
  fi
}

count_saved() {
  find "$1/artigos" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l
}

# Só vale como "no ar" se a página responde de verdade
wait_ready() {
  local code
  for _ in $(seq 1 30); do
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

cmd_setup() {
  need_podman
  say "${B}Configuração do Salvos${Z}"
  local cur dir p
  cur=$(data_dir); [ -z "$cur" ] && cur="$PWD/dados"

  while :; do
    read -r -e -i "$cur" -p "Pasta onde guardar os artigos salvos: " dir
    dir=${dir/#\~/$HOME}
    if [ -d "$dir" ]; then break; fi
    if ask_yn "Essa pasta não existe. Criar $dir?" s && mkdir -p "$dir"; then break; fi
    err "Escolha uma pasta que exista ou possa ser criada."
  done
  dir=$(readlink -f "$dir")
  if [ -d "$dir/artigos" ]; then
    ok "Encontrei $(count_saved "$dir") itens salvos nessa pasta."
  fi

  cur=$(port)
  while :; do
    read -r -e -i "$cur" -p "Porta de acesso: " p
    case $p in ''|*[!0-9]*) err "Use só números."; continue ;; esac
    if [ "$p" -lt 1024 ] || [ "$p" -gt 65535 ]; then err "Use uma porta entre 1024 e 65535."; continue; fi
    if port_busy "$p" && ! { is_running && [ "$p" = "$(port)" ]; }; then
      err "A porta $p já está em uso por outro programa. Escolha outra."
      continue
    fi
    break
  done

  local b=127.0.0.1
  say "${D}Abrir também no celular? Qualquer aparelho da sua rede Wi-Fi poderia ler e apagar seus salvos.${Z}"
  if ask_yn "Liberar o acesso pelo celular (mesma rede)?" n; then b=0.0.0.0; fi

  env_set SALVOS_DATA "$dir"
  env_set SALVOS_PORT "$p"
  env_set SALVOS_BIND "$b"
  ok "Salvo em .env"

  if is_running; then
    if ask_yn "O Salvos está rodando. Reiniciar para aplicar?" s; then cmd_restart; fi
  elif ask_yn "Iniciar o Salvos agora?" s; then
    cmd_start
  fi
}

cmd_start() {
  need_podman
  if [ ! -f "$ENV_FILE" ] || [ -z "$(data_dir)" ]; then
    note "Primeira vez por aqui: vamos configurar."
    cmd_setup
    return
  fi
  if [ ! -d "$(data_dir)" ]; then
    err "A pasta de dados não existe mais: $(data_dir)"
    note "Rode ./salvos.sh setup para escolher outra."
    return 1
  fi
  if is_running; then
    ok "O Salvos já está rodando."
    show_address
    return
  fi
  podman rm -f "$NAME" >/dev/null 2>&1   # sobra de uma execução anterior
  ensure_network
  say "Iniciando... (na primeira vez a imagem é construída e pode levar alguns minutos)"
  if compose up -d; then
    if wait_ready; then
      ok "Salvos no ar."
      show_address
    else
      err "O container subiu, mas a página não responde. Veja o motivo com: ./salvos.sh logs"
      return 1
    fi
  else
    err "Não consegui iniciar. Veja o motivo com: ./salvos.sh logs"
    return 1
  fi
}

cmd_stop() {
  need_podman
  if is_running; then
    podman stop "$NAME" >/dev/null && ok "Salvos parado."
  else
    note "O Salvos já está parado."
  fi
}

cmd_restart() { cmd_stop; cmd_start; }

cmd_update() {  # reconstrói a imagem (use depois de baixar uma versão nova do código)
  need_podman
  [ -f "$ENV_FILE" ] || { cmd_setup; return; }
  podman rm -f "$NAME" >/dev/null 2>&1
  ensure_network
  say "Reconstruindo a imagem..."
  if compose up -d --build; then
    ok "Salvos atualizado e rodando."
    show_address
  else
    err "A atualização falhou."
    return 1
  fi
}

cmd_status() {
  need_podman
  local dir
  dir=$(data_dir)
  if is_running; then
    ok "Salvos rodando"
    show_address
  else
    note "Salvos parado (./salvos.sh start para iniciar)"
  fi
  if [ -n "$dir" ]; then
    say "  dados:      $dir ${D}($(count_saved "$dir") itens salvos, $(du -sh "$dir" 2>/dev/null | cut -f1))${Z}"
  else
    say "  dados:      ${D}ainda não configurado${Z}"
  fi
}

cmd_save() {  # ./salvos.sh salvar LINK: salva sem abrir o navegador
  need_podman
  if ! is_running; then err "Inicie o Salvos antes (./salvos.sh start)."; return 1; fi
  [ -n "${1:-}" ] || { err "Use: ./salvos.sh salvar https://site.com/artigo"; return 1; }
  local out
  out=$(podman exec -i "$NAME" python - "$1" <<'PY'
import json, sys, urllib.request
req = urllib.request.Request("http://127.0.0.1:8000/api/items", method="POST",
    data=json.dumps({"url": sys.argv[1]}).encode(),
    headers={"Content-Type": "application/json", "X-Salvos": "1"})
try:
    r = json.load(urllib.request.urlopen(req, timeout=90))
    print(("Já estava salvo: " if r["existing"] else "Salvo: ") + r["item"]["title"])
except urllib.error.HTTPError as e:
    print("ERRO: " + json.load(e).get("detail", "falhou")); sys.exit(1)
PY
  ) && ok "$out" || { err "${out#ERRO: }"; return 1; }
}

cmd_logs() {
  need_podman
  trap ':' INT   # Ctrl+C encerra só os logs, não o menu
  podman logs -f --tail 50 "$NAME"
  trap - INT
}

usage() {
  cat <<EOT
${B}salvos.sh${Z}: gerencia o Salvos

  ./salvos.sh              abre o menu
  ./salvos.sh start        inicia (configura na primeira vez)
  ./salvos.sh stop         para
  ./salvos.sh restart      reinicia
  ./salvos.sh status       mostra se está rodando, endereços e pasta de dados
  ./salvos.sh salvar LINK  salva um link direto do terminal
  ./salvos.sh setup        escolhe a pasta de dados e a porta
  ./salvos.sh logs         acompanha os registros (Ctrl+C sai)
  ./salvos.sh update       reconstrói a imagem (depois de baixar uma versão nova)
EOT
}

menu() {
  local o
  while :; do
    echo
    say "${B}salvos${Z}${G}_${Z}"
    if is_running; then ok "rodando"; show_address; else note "parado"; fi
    echo
    say "  1) iniciar         4) salvar um link"
    say "  2) parar           5) configurar pasta e porta"
    say "  3) reiniciar       6) ver logs"
    say "  u) atualizar       0) sair"
    read -r -p "> " o
    case $o in
      1) cmd_start ;;
      2) cmd_stop ;;
      3) cmd_restart ;;
      4) read -r -p "Link: " l; cmd_save "$l" ;;
      5) cmd_setup ;;
      6) cmd_logs ;;
      u|U) cmd_update ;;
      0|q|Q) return ;;
      *) ;;
    esac
  done
}

case "${1:-menu}" in
  menu)                        need_podman; menu ;;
  start|iniciar)               cmd_start ;;
  stop|parar)                  cmd_stop ;;
  restart|reiniciar)           cmd_restart ;;
  status)                      cmd_status ;;
  salvar|save)                 shift; cmd_save "$@" ;;
  setup|config|configurar)     cmd_setup ;;
  logs)                        cmd_logs ;;
  update|atualizar)            cmd_update ;;
  help|ajuda|-h|--help)        usage ;;
  *)                           usage; exit 1 ;;
esac
