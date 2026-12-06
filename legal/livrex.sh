#!/usr/bin/env bash
# livrex.sh: inicia, para e gerencia o Livrex (Podman).
# Sem argumentos abre um menu; com argumentos roda direto (veja ./livrex.sh ajuda).
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

NAME=livrex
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

ask_yn() {  # ask_yn "pergunta" s|n  -> sucesso se a resposta for sim
  local a
  read -r -p "$1 [$2] " a
  a=${a:-$2}
  case ${a,,} in s|sim|y|yes) return 0 ;; *) return 1 ;; esac
}

# ---------- que tipo de sistema é este? (só para mostrar a dica certa) ----------
is_atomic() { command -v rpm-ostree >/dev/null 2>&1; }   # Bazzite, Silverblue, Aurora...

install_hint() {  # install_hint podman|compose
  case "$1" in
    podman)
      if is_atomic; then printf '%s' "o Bazzite já inclui o Podman (confira com: podman --version)"
      elif command -v apt >/dev/null 2>&1; then printf '%s' "sudo apt install podman"
      elif command -v dnf >/dev/null 2>&1; then printf '%s' "sudo dnf install podman"
      else printf '%s' "instale o podman pelo gerenciador de pacotes da sua distribuição"; fi ;;
    compose)
      if is_atomic; then printf '%s' "pip install --user podman-compose"
      elif command -v apt >/dev/null 2>&1; then printf '%s' "sudo apt install podman-compose"
      elif command -v dnf >/dev/null 2>&1; then printf '%s' "sudo dnf install podman-compose"
      else printf '%s' "instale o podman-compose pelo gerenciador de pacotes da sua distribuição"; fi ;;
  esac
}

firewall_hint() {  # firewall_hint PORTA  (vazio se não reconhecer o firewall)
  if command -v firewall-cmd >/dev/null 2>&1; then
    printf '%s' "sudo firewall-cmd --add-port=$1/tcp --permanent && sudo firewall-cmd --reload"
  elif command -v ufw >/dev/null 2>&1; then
    printf '%s' "sudo ufw allow $1/tcp"
  fi
}

need_podman() {
  command -v podman >/dev/null 2>&1 || { err "Podman não encontrado. $(install_hint podman)"; exit 1; }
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
    err "Falta um provedor de compose. Instale com: $(install_hint compose)"
    return 1
  fi
}

# ---------- configuração (.env) ----------

# O .env é lido e escrito linha a linha (nunca executado): caminhos com espaço ou $ não viram
# outro caminho, e as outras linhas (comentários, LIVREX_HOST...) são preservadas.
env_get() {  # env_get CHAVE
  local line="" v
  [ -f "$ENV_FILE" ] && line=$(grep -E "^[[:space:]]*$1=" "$ENV_FILE" | tail -n1)
  v=${line#*=}
  v=${v%$'\r'}
  case "$v" in
    \"*\") v=${v#\"}; v=${v%\"} ;;
    \'*\') v=${v#\'}; v=${v%\'} ;;
  esac
  printf '%s' "$v"
}

env_set() {  # env_set CHAVE VALOR
  local key=$1 val=$2 tmp
  case "$val" in
    *\'*) err "O valor tem aspas simples ('), que não dá para gravar com segurança no .env."; return 1 ;;
    *[[:space:]\#\$\"\\\`]*) val="'$val'" ;;
  esac
  [ -f "$ENV_FILE" ] || : > "$ENV_FILE"
  tmp=$(mktemp "${ENV_FILE}.XXXXXX") || return 1
  K="$key" V="$val" awk '
    BEGIN { k = ENVIRON["K"]; v = ENVIRON["V"]; done = 0 }
    $0 ~ ("^[[:space:]]*" k "=") { if (!done) { print k "=" v; done = 1 } ; next }
    { print }
    END { if (!done) print k "=" v }
  ' "$ENV_FILE" > "$tmp" && mv "$tmp" "$ENV_FILE" || { rm -f "$tmp"; return 1; }
}

books_dir() { env_get LIVREX_BOOKS; }
port() { local p; p=$(env_get LIVREX_PORT); echo "${p:-8100}"; }

count_books() {
  find "$1" -type f \( -iname '*.pdf' -o -iname '*.epub' \) 2>/dev/null | wc -l
}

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
  ip=$(env_get LIVREX_HOST)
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
  if [ -n "$ip" ]; then
    say "  no celular: ${B}http://$ip:$p${Z}  ${D}(mesmo Wi-Fi; ./livrex.sh qr mostra o QR code)${Z}"
  fi
}

# Pergunta com valor sugerido -> resposta em REPLY_VAL. Num terminal normal usa o readline (dá para editar a
# sugestão). Quando a central (./lab) ou outro programa está respondendo, usa uma pergunta simples:
# Enter aceita a sugestão, ou escreva o valor inteiro.
ask_default() {  # ask_default "pergunta" "sugestão"
  local prompt=$1 def=$2
  if [ -n "${LAB_MANAGED:-}" ]; then
    read -r -p "$prompt [$def]: " REPLY_VAL
    REPLY_VAL=${REPLY_VAL:-$def}
  else
    read -r -e -i "$def" -p "$prompt: " REPLY_VAL
  fi
}

# ---------- comandos ----------

cmd_setup() {
  need_podman
  say "${B}Configuração do Livrex${Z}"
  local cur books n p
  cur=$(books_dir); [ -z "$cur" ] && cur="$HOME/livros"

  while :; do
    ask_default "Pasta dos livros" "$cur"; books=$REPLY_VAL
    books=${books/#\~/$HOME}
    if [ -d "$books" ]; then break; fi
    err "Essa pasta não existe: $books"
  done
  books=$(readlink -f "$books")
  n=$(count_books "$books")
  if [ "$n" -gt 0 ]; then
    ok "Encontrei $n livros (PDF/EPUB) nessa pasta."
  else
    note "Ainda não há PDF nem EPUB nessa pasta (tudo bem, é só colocar depois)."
  fi

  cur=$(port)
  while :; do
    ask_default "Porta de acesso" "$cur"; p=$REPLY_VAL
    case $p in ''|*[!0-9]*) err "Use só números."; continue ;; esac
    if [ "$p" -lt 1024 ] || [ "$p" -gt 65535 ]; then err "Use uma porta entre 1024 e 65535."; continue; fi
    if port_busy "$p" && ! { is_running && [ "$p" = "$(port)" ]; }; then
      err "A porta $p já está em uso por outro programa. Escolha outra."
      continue
    fi
    break
  done

  env_set LIVREX_BOOKS "$books" || return 1
  env_set LIVREX_PORT "$p" || return 1
  ok "Salvo em .env"

  if is_running; then
    if ask_yn "O Livrex está rodando. Reiniciar para aplicar?" s; then cmd_restart; fi
  elif ask_yn "Iniciar o Livrex agora?" s; then
    cmd_start
  fi
}

cmd_start() {
  need_podman
  if [ ! -f "$ENV_FILE" ] || [ -z "$(books_dir)" ]; then
    note "Primeira vez por aqui: vamos configurar."
    cmd_setup
    return
  fi
  if [ ! -d "$(books_dir)" ]; then
    err "A pasta de livros não existe mais: $(books_dir)"
    note "Se os livros estão num HD externo, confira se ele está montado (abra-o no gerenciador de arquivos)."
    note "Para escolher outra pasta: ./livrex.sh setup"
    return 1
  fi
  if is_running; then
    ok "O Livrex já está rodando."
    show_address
    return
  fi
  podman rm -f "$NAME" >/dev/null 2>&1   # sobra de uma execução anterior
  ensure_network
  say "Iniciando... (na primeira vez a imagem é construída e pode levar alguns minutos)"
  if compose up -d; then
    ok "Livrex iniciado."
    show_address
  else
    err "Não consegui iniciar. Veja o motivo com: ./livrex.sh logs"
    return 1
  fi
}

cmd_stop() {
  need_podman
  if is_running; then
    podman stop "$NAME" >/dev/null && ok "Livrex parado."
  else
    note "O Livrex já está parado."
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
    ok "Livrex atualizado e rodando."
    show_address
  else
    err "A atualização falhou."
    return 1
  fi
}

cmd_status() {
  need_podman
  local books
  books=$(books_dir)
  if is_running; then
    ok "Livrex rodando"
    show_address
  else
    note "Livrex parado (./livrex.sh start para iniciar)"
  fi
  if [ -n "$books" ] && [ ! -d "$books" ]; then
    say "  livros:     $books ${R}(pasta não encontrada: o disco está montado?)${Z}"
  elif [ -n "$books" ]; then
    say "  livros:     $books ${D}($(count_books "$books") arquivos PDF/EPUB)${Z}"
  else
    say "  livros:     ${D}ainda não configurado${Z}"
  fi
  if is_running; then
    say "  cofre:      $(podman exec "$NAME" python -m app.vault status 2>/dev/null || echo '?')"
  fi
}

cmd_qr() {
  need_podman
  if ! is_running; then err "O Livrex não está rodando. Inicie com ./livrex.sh start"; return 1; fi
  local ip url
  ip=$(lan_ip)
  if [ -z "$ip" ]; then err "Não consegui descobrir o IP do PC na rede."; return 1; fi
  url="http://$ip:$(port)"
  echo
  podman exec "$NAME" python -m app.qr "$url" 2>/dev/null || note "(não consegui desenhar o QR code)"
  echo
  say "  ${B}$url${Z}"
  note "  Celular e PC precisam estar no mesmo Wi-Fi."
  local fw; fw=$(firewall_hint "$(port)")
  [ -z "$fw" ] || note "  Se não abrir, libere a porta no firewall: $fw"
}

cmd_pin() {
  need_podman
  if ! is_running; then err "Inicie o Livrex antes (./livrex.sh start)."; return 1; fi
  if [ "${1:-}" = "remover" ]; then
    podman exec "$NAME" python -m app.vault remove
    return
  fi
  local a b
  say "O PIN abre o cofre: as pastas marcadas com .privado só aparecem depois dele."
  say "Use de 4 a 12 números. (Para remover o PIN: ./livrex.sh pin remover)"
  read -r -s -p "Novo PIN: " a; echo
  read -r -s -p "Repita o PIN: " b; echo
  if [ "$a" != "$b" ]; then err "Os PINs não são iguais."; return 1; fi
  case $a in ''|*[!0-9]*) err "Use só números."; return 1 ;; esac
  if [ "${#a}" -lt 4 ] || [ "${#a}" -gt 12 ]; then err "O PIN precisa ter de 4 a 12 números."; return 1; fi
  if printf '%s\n' "$a" | podman exec -i "$NAME" python -m app.vault set >/dev/null; then
    ok "PIN definido."
    note "  Abra o cofre clicando na barrinha verde ao lado da logo."
    note "  Para esconder uma pasta: ./livrex.sh esconder"
  else
    err "Não consegui salvar o PIN."
    return 1
  fi
}

# Escolhe uma pasta dentro da pasta de livros (com Tab para completar)
pick_folder() {  # pick_folder "argumento opcional"
  local books p
  books=$(books_dir)
  if [ -z "$books" ] || [ ! -d "$books" ]; then err "Configure a pasta de livros primeiro (./livrex.sh setup)."; return 1; fi
  p=${1:-}
  if [ -z "$p" ]; then
    pushd "$books" >/dev/null || return 1
    read -r -e -p "Pasta (dentro de $books, Tab completa): " p
    popd >/dev/null || return 1
  fi
  p=${p%/}
  if [ -z "$p" ] || [ ! -d "$books/$p" ]; then err "Pasta não encontrada: $p"; return 1; fi
  PICKED="$books/$p"
}

cmd_hide() {
  PICKED=
  pick_folder "${1:-}" || return 1
  if [ -e "$PICKED/.privado" ]; then note "Essa pasta já está no cofre."; return; fi
  if touch "$PICKED/.privado"; then
    ok "Pasta escondida: agora só aparece com o cofre aberto."
  else
    err "Não consegui criar o arquivo .privado nessa pasta (permissão?)."
    return 1
  fi
}

cmd_unhide() {
  PICKED=
  pick_folder "${1:-}" || return 1
  if [ ! -e "$PICKED/.privado" ]; then note "Essa pasta não está no cofre."; return; fi
  rm -f "$PICKED/.privado" && ok "Pasta tirada do cofre: volta a aparecer para todos."
}

cmd_autostart() {  # liga o Livrex junto com o computador (Podman sem root)
  need_podman
  if ! command -v systemctl >/dev/null 2>&1 || ! command -v loginctl >/dev/null 2>&1; then
    err "Não encontrei systemctl/loginctl; este comando precisa do systemd."
    return 1
  fi
  local books; books=$(books_dir)
  case "$books" in
    /run/media/*|/media/*)
      note "Seus livros estão em $books (disco montado pelo gerenciador de arquivos)."
      note "Esse disco só aparece depois que você entra na sessão; se o Livrex subir antes, não acha a pasta."
      note "Para disco permanente, monte por /etc/fstab (ex.: /var/mnt/livros, com nofail) e rode ./livrex.sh setup."
      note "Se isso acontecer, depois de abrir a sessão basta rodar: ./livrex.sh start" ;;
  esac
  say "Ligando o início automático com o PC..."
  if loginctl enable-linger "${USER:-$(id -un)}" && systemctl --user enable --now podman-restart.service; then
    ok "Pronto: o Livrex volta sozinho quando o computador ligar."
  else
    err "Não consegui ativar. Tente manualmente: systemctl --user enable --now podman-restart.service"
    return 1
  fi
}

cmd_logs() {
  need_podman
  trap ':' INT   # Ctrl+C encerra só os logs, não o menu
  podman logs -f --tail 50 "$NAME"
  trap - INT
}

usage() {
  cat <<EOF
${B}livrex.sh${Z}: gerencia o Livrex

  ./livrex.sh              abre o menu
  ./livrex.sh start        inicia (configura na primeira vez)
  ./livrex.sh stop         para
  ./livrex.sh restart      reinicia
  ./livrex.sh status       mostra se está rodando, endereços e pasta de livros
  ./livrex.sh qr           QR code para abrir no celular
  ./livrex.sh pin          define ou troca o PIN do cofre  (pin remover: tira o PIN)
  ./livrex.sh esconder     coloca uma pasta no cofre (cria o arquivo .privado)
  ./livrex.sh mostrar      tira uma pasta do cofre
  ./livrex.sh setup        escolhe a pasta de livros e a porta  (também: configurar, pasta)
  ./livrex.sh logs         acompanha os registros (Ctrl+C sai)
  ./livrex.sh update       reconstrói a imagem (depois de baixar uma versão nova)
  ./livrex.sh autostart    liga o Livrex junto com o computador
EOF
}

menu() {
  local o
  while :; do
    echo
    say "${B}livrex${Z}${G}_${Z}"
    if is_running; then ok "rodando"; show_address; else note "parado"; fi
    echo
    say "  1) iniciar         5) PIN do cofre"
    say "  2) parar           6) esconder pasta no cofre"
    say "  3) reiniciar       7) tirar pasta do cofre"
    say "  4) QR code         8) configurar pasta e porta"
    say "  9) ver logs        u) atualizar        a) iniciar com o PC"
    say "  0) sair"
    read -r -p "> " o
    case $o in
      1) cmd_start ;;
      2) cmd_stop ;;
      3) cmd_restart ;;
      4) cmd_qr ;;
      5) cmd_pin ;;
      6) cmd_hide ;;
      7) cmd_unhide ;;
      8) cmd_setup ;;
      9) cmd_logs ;;
      u|U) cmd_update ;;
      a|A) cmd_autostart ;;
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
  qr|qrcode)                   cmd_qr ;;
  pin)                         shift; cmd_pin "$@" ;;
  esconder|hide)               shift; cmd_hide "$@" ;;
  mostrar|show)                shift; cmd_unhide "$@" ;;
  setup|config|configurar|pasta) cmd_setup ;;
  logs)                        cmd_logs ;;
  update|atualizar)            cmd_update ;;
  autostart|boot)              cmd_autostart ;;
  help|ajuda|-h|--help)        usage ;;
  *)                           usage; exit 1 ;;
esac
