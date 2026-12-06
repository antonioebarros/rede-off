#!/usr/bin/env bash
# downloads.sh: inicia, para e gerencia o Tubee Downloads (Podman).
# Sem argumentos abre um menu; com argumentos roda direto (veja ./downloads.sh ajuda).
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

NAME=tubee-downloads
IMAGE=localhost/tubee-downloads:latest
ENV_FILE=.env

if [ -t 1 ]; then
  B=$'\e[1m'; D=$'\e[2m'; G=$'\e[38;5;178m'; R=$'\e[38;5;203m'; Z=$'\e[0m'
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

file_get() {  # file_get ARQUIVO CHAVE  -> valor sem aspas
  [ -f "$1" ] || return 0
  sed -n "s/^$2=//p" "$1" | tail -n1 | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'\$//"
}
env_get() { file_get "$ENV_FILE" "$1"; }

env_set() {  # env_set CHAVE VALOR
  touch "$ENV_FILE"
  if grep -q "^$1=" "$ENV_FILE"; then
    local v=${2//\\/\\\\}; v=${v//&/\\&}; v=${v//|/\\|}
    sed -i "s|^$1=.*|$1=$v|" "$ENV_FILE"
  else
    printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
  fi
}

port() { local p; p=$(env_get DL_PORT); echo "${p:-8120}"; }
bind() { local b; b=$(env_get DL_BIND); echo "${b:-127.0.0.1}"; }

is_running() {
  [ "$(podman inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null)" = "true" ]
}

image_exists() { podman image exists "$IMAGE" 2>/dev/null; }

port_busy() {
  if command -v ss >/dev/null 2>&1; then
    ss -ltnH "sport = :$1" 2>/dev/null | grep -q .
  else
    (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
  fi
}

lan_ip() {
  local ip c
  ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n1)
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
    note "  só este PC abre o Tubee Downloads (para outros aparelhos: ./downloads.sh setup)"
  fi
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

# O Podman usa /var/tmp para arquivos temporários de imagem, e essa pasta costuma ficar numa
# partição pequena. Aqui usamos uma pasta no disco do projeto (data/tmp) e conferimos o espaço antes.
check_space() {
  local root free d
  root=$(podman info --format '{{.Store.GraphRoot}}' 2>/dev/null)
  for d in "$root" "$PWD/data/tmp"; do
    [ -n "$d" ] && [ -d "$d" ] || continue
    free=$(df -Pk "$d" 2>/dev/null | awk 'NR==2 {print $4}')
    if [ -n "$free" ] && [ "$free" -lt 2097152 ]; then
      err "Pouco espaço em $d: $((free / 1024)) MB livres (construir a imagem precisa de uns 2 GB)."
      note "Veja o uso com:  df -h ~   e   podman system df"
      note "Para liberar o que sobrou de builds antigos:  podman system prune"
      return 1
    fi
  done
}

build_image() {  # build_image [refresh]  (refresh = baixa um yt-dlp novo)
  local arg=()
  [ "${1:-}" = refresh ] && arg=(--build-arg "YTDLP_REFRESH=$(date +%s)")
  mkdir -p data/tmp
  check_space || return 1
  say "Construindo a imagem... (na primeira vez baixa o ffmpeg, o Deno e o yt-dlp; pode levar alguns minutos)"
  TMPDIR="$PWD/data/tmp" podman build "${arg[@]}" -t "$IMAGE" .
  local rc=$?
  rm -rf data/tmp
  return $rc
}

ask_dir() {  # ask_dir "pergunta" PADRÃO obrigatório(s|n) -> imprime a pasta escolhida (ou vazio)
  local q=$1 cur=$2 req=$3 dir
  while :; do
    read -r -e -i "$cur" -p "$q" dir
    dir=${dir/#\~/$HOME}
    if [ -z "$dir" ] && [ "$req" = n ]; then return 0; fi
    if [ -z "$dir" ]; then err "Essa pasta é obrigatória." >&2; continue; fi
    if [ ! -d "$dir" ]; then
      if ask_yn "Essa pasta não existe. Criar $dir?" s >&2 && mkdir -p "$dir"; then :; else err "Escolha uma pasta que exista ou possa ser criada." >&2; continue; fi
    fi
    if [ ! -w "$dir" ]; then err "Sem permissão para gravar em $dir." >&2; continue; fi
    readlink -f "$dir"
    return 0
  done
}

# ---------- comandos ----------

cmd_setup() {
  need_podman
  say "${B}Configuração do Tubee Downloads${Z}"
  local cur vids music p b
  cur=$(env_get DL_VIDEOS)
  [ -z "$cur" ] && cur=$(file_get ../tubee/.env TUBEE_VIDEOS)
  note "Os vídeos baixados vão para a pasta de vídeos do Tubee, para aparecerem lá."
  vids=$(ask_dir "Pasta de vídeos (a mesma do Tubee): " "$cur" s)

  cur=$(env_get DL_MUSIC)
  case $cur in ./data/sem-musica|'') cur=$(file_get ../radiox/.env MUSIC_PATH) ;; esac
  note "Opcional: pasta de músicas do Radio X, para a opção \"só áudio\". Deixe vazio para pular."
  music=$(ask_dir "Pasta de músicas (vazio = pular): " "$cur" n)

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

  b=127.0.0.1
  say "${D}Abrir também para outros aparelhos da rede? Eles poderiam mandar o seu PC baixar coisas.${Z}"
  if ask_yn "Liberar o acesso pela rede (celular, TV...)?" n; then b=0.0.0.0; fi

  env_set DL_VIDEOS "$vids"
  if [ -n "$music" ]; then
    env_set DL_MUSIC "$music"; env_set DL_MUSIC_ENABLED 1
  else
    mkdir -p data/sem-musica
    env_set DL_MUSIC ./data/sem-musica; env_set DL_MUSIC_ENABLED 0
  fi
  env_set DL_PORT "$p"
  env_set DL_BIND "$b"
  ok "Salvo em .env"

  if is_running; then
    if ask_yn "Está rodando. Reiniciar para aplicar?" s; then cmd_restart; fi
  elif ask_yn "Iniciar agora?" s; then
    cmd_start
  fi
}

cmd_start() {
  need_podman
  if [ ! -f "$ENV_FILE" ] || [ -z "$(env_get DL_VIDEOS)" ]; then
    note "Primeira vez por aqui: vamos configurar."
    cmd_setup
    return
  fi
  if [ ! -d "$(env_get DL_VIDEOS)" ]; then
    err "A pasta de vídeos não existe mais: $(env_get DL_VIDEOS)"
    note "Rode ./downloads.sh setup para escolher outra."
    return 1
  fi
  if is_running; then
    ok "O Tubee Downloads já está rodando."
    show_address
    return
  fi
  mkdir -p data/sem-musica
  podman rm -f "$NAME" >/dev/null 2>&1
  ensure_network
  if ! image_exists; then build_image || { err "O build falhou. Veja \"Se o build falhar\" no README."; return 1; }; fi
  say "Iniciando..."
  if compose up -d; then
    if wait_ready; then
      ok "Tubee Downloads no ar."
      show_address
    else
      err "O container subiu, mas a página não responde. Veja o motivo com: ./downloads.sh logs"
      return 1
    fi
  else
    err "Não consegui iniciar. Veja o motivo com: ./downloads.sh logs"
    return 1
  fi
}

cmd_stop() {
  need_podman
  if is_running; then
    podman stop "$NAME" >/dev/null && ok "Tubee Downloads parado."
  else
    note "Já está parado."
  fi
}

cmd_restart() { cmd_stop; cmd_start; }

cmd_update() {  # baixa um yt-dlp novo e refaz a imagem (use quando algum site parar de funcionar)
  need_podman
  [ -f "$ENV_FILE" ] || { cmd_setup; return; }
  build_image refresh || { err "A atualização falhou."; return 1; }
  podman rm -f "$NAME" >/dev/null 2>&1
  ensure_network
  mkdir -p data/sem-musica
  if compose up -d && wait_ready; then
    ok "Atualizado: yt-dlp $(podman exec "$NAME" yt-dlp --version 2>/dev/null)"
    show_address
  else
    err "Atualizou a imagem, mas não subiu. Veja: ./downloads.sh logs"
    return 1
  fi
}

cmd_status() {
  need_podman
  if is_running; then
    ok "Tubee Downloads rodando  ${D}(yt-dlp $(podman exec "$NAME" yt-dlp --version 2>/dev/null))${Z}"
    show_address
  else
    note "Parado (./downloads.sh start para iniciar)"
  fi
  say "  vídeos:     $(env_get DL_VIDEOS)"
  if [ "$(env_get DL_MUSIC_ENABLED)" = 1 ]; then say "  músicas:    $(env_get DL_MUSIC)"; else say "  músicas:    ${D}desligado (sem \"só áudio\")${Z}"; fi
}

cmd_logs() {
  need_podman
  trap ':' INT   # Ctrl+C encerra só os logs, não o menu
  podman logs -f --tail 50 "$NAME"
  trap - INT
}

usage() {
  cat <<EOT
${B}downloads.sh${Z}: gerencia o Tubee Downloads

  ./downloads.sh            abre o menu
  ./downloads.sh start      inicia (configura na primeira vez)
  ./downloads.sh stop       para
  ./downloads.sh restart    reinicia
  ./downloads.sh status     mostra se está rodando, endereços, pastas e a versão do yt-dlp
  ./downloads.sh setup      escolhe as pastas, a porta e quem pode acessar
  ./downloads.sh logs       acompanha os registros (Ctrl+C sai)
  ./downloads.sh update     baixa um yt-dlp novo (quando algum site parar de funcionar)
EOT
}

menu() {
  local o
  while :; do
    echo
    say "${B}Tubee Downloads${Z}"
    if is_running; then ok "rodando"; show_address; else note "parado"; fi
    echo
    say "  1) iniciar         4) configurar pastas e porta"
    say "  2) parar           5) ver logs"
    say "  3) reiniciar       u) atualizar o yt-dlp      0) sair"
    read -r -p "> " o
    case $o in
      1) cmd_start ;;
      2) cmd_stop ;;
      3) cmd_restart ;;
      4) cmd_setup ;;
      5) cmd_logs ;;
      u|U) cmd_update ;;
      0|q|Q) return ;;
      *) ;;
    esac
  done
}

case "${1:-menu}" in
  menu)                    need_podman; menu ;;
  start|iniciar)           cmd_start ;;
  stop|parar)              cmd_stop ;;
  restart|reiniciar)       cmd_restart ;;
  status)                  cmd_status ;;
  setup|config|configurar) cmd_setup ;;
  logs)                    cmd_logs ;;
  update|atualizar)        cmd_update ;;
  help|ajuda|-h|--help)    usage ;;
  *)                       usage; exit 1 ;;
esac
