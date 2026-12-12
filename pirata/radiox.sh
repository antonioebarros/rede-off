#!/usr/bin/env bash
# Radio X - configurar, iniciar e abrir no celular (QR code)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

NAME=radiox
IMAGE=radiox
ENV_FILE=.env
RECREATE=0   # 1 = recria o container mesmo que já esteja rodando (setup, update)

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m  %s\n' "$*" >&2; }
die()  { printf '\033[1;31mxx\033[0m  %s\n' "$*" >&2; exit 1; }
ask()  { local r; read -r -p "$1" r; echo "${r:-$2}"; }
yes_no() { local r; r=$(ask "$1" "$2"); [[ "$r" =~ ^[sSyY] ]]; }

# ---------- que tipo de sistema é este? (só para mostrar a dica certa) ----------
is_atomic() { command -v rpm-ostree >/dev/null 2>&1; }   # Bazzite, Silverblue, Aurora...

install_hint() { # install_hint podman|compose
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

firewall_hint() { # firewall_hint PORTA  (vazio se não reconhecer o firewall)
  if command -v firewall-cmd >/dev/null 2>&1; then
    printf '%s' "sudo firewall-cmd --add-port=$1/tcp --permanent && sudo firewall-cmd --reload"
  elif command -v ufw >/dev/null 2>&1; then
    printf '%s' "sudo ufw allow $1/tcp"
  fi
}

need_podman() {
  command -v podman >/dev/null || die "Podman não encontrado. $(install_hint podman)"
}

# Rede compartilhada com os outros serviços e com a central (./lab). Cria se não existir.
ensure_network() {
  podman network inspect lab >/dev/null 2>&1 || podman network create lab >/dev/null 2>&1
}

# Igual ao Livrex e ao Tubee: o container é criado pelo compose.yaml
compose() {
  local extra
  extra=$(env_get MUSIC_EXTRA_PATH "")
  if [ -n "$extra" ] && [ -d "$extra" ]; then
    export MUSIC_EXTRA_MOUNT="$extra"
  else
    mkdir -p "$PWD/.vazio"
    export MUSIC_EXTRA_MOUNT="$PWD/.vazio"
  fi
  if podman compose version >/dev/null 2>&1; then
    podman compose "$@"
  elif command -v podman-compose >/dev/null 2>&1; then
    podman-compose "$@"
  else
    die "Falta um provedor de compose. Instale: $(install_hint compose)"
  fi
}

# O .env é lido e escrito linha a linha (nunca executado), então caminhos com espaço, aspas
# ou $ não viram outro caminho, e outras chaves (ex.: AUTO_SCAN_SECONDS) são preservadas.
env_get() { # env_get CHAVE [padrão]
  local line="" v
  [ -f "$ENV_FILE" ] && { line=$(grep -E "^[[:space:]]*$1=" "$ENV_FILE" | tail -n1 || true); }
  v=${line#*=}
  v=${v%$'\r'}
  case "$v" in
    \"*\") v=${v#\"}; v=${v%\"} ;;
    \'*\') v=${v#\'}; v=${v%\'} ;;
  esac
  if [ -n "$v" ]; then printf '%s' "$v"; else printf '%s' "${2:-}"; fi
}

env_set() { # env_set CHAVE VALOR  (troca a linha se existir, senão acrescenta; preserva o resto)
  local key=$1 val=$2 tmp
  case "$val" in
    *\'*) die "O valor tem aspas simples ('), que não dá para gravar com segurança no .env." ;;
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

load_env() {
  MUSIC_PATH=$(env_get MUSIC_PATH "")
  PORT=$(env_get PORT 8090)
}

lan_ip() {
  local ip
  ip=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){print $(i+1); exit}}') || true
  [ -n "${ip:-}" ] || ip=$(hostname -I 2>/dev/null | awk '{print $1}') || true
  echo "${ip:-127.0.0.1}"
}

AUDIO_FIND=( \( -iname '*.mp3' -o -iname '*.flac' -o -iname '*.ogg' -o -iname '*.oga' -o -iname '*.opus' -o -iname '*.m4a' -o -iname '*.aac' -o -iname '*.wav' \) )

# Áudio dentro de pastas de artista (é o que aparece na biblioteca)
count_audio() { find "$1" -mindepth 2 -type f "${AUDIO_FIND[@]}" 2>/dev/null | wc -l; }
# Áudio solto direto na pasta de músicas (NÃO aparece: cada artista precisa de uma pasta)
count_loose() { find "$1" -maxdepth 1 -type f "${AUDIO_FIND[@]}" 2>/dev/null | wc -l; }

warn_loose() {
  local l; l=$(count_loose "$1")
  if [ "$l" -gt 0 ]; then
    warn "$l arquivo(s) de áudio soltos direto em $1 não vão aparecer."
    warn "Coloque-os dentro de uma pasta de artista (ex.: $1/Artista/Álbum/faixa.mp3)."
  fi
}

is_running() { [ "$(podman inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null || true)" = "true" ]; }

wait_ready() {
  # Só vale como "no ar" se a página responder de verdade (a porta aberta não basta:
  # o Podman aceita conexão mesmo com o app caído por dentro).
  local code
  for _ in $(seq 1 30); do
    is_running || { sleep 1; continue; }
    if command -v curl >/dev/null 2>&1; then
      code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:$PORT/" 2>/dev/null) || code=000
      [ "$code" != "000" ] && return 0
    else
      python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:$PORT/', timeout=2)" 2>/dev/null && return 0
    fi
    sleep 1
  done
  return 1
}

cmd_setup() {
  need_podman
  load_env
  say "Configuração do Radio X"
  local dflt="${MUSIC_PATH:-$HOME/Música}"
  local m
  while true; do
    m=$(ask "Pasta das músicas [$dflt]: " "$dflt")
    m="${m/#\~/$HOME}"
    [ -d "$m" ] && break
    warn "Pasta não encontrada: $m"
  done
  m=$(readlink -f "$m")
  local n
  n=$(count_audio "$m")
  say "Encontrei $n arquivos de áudio dentro de pastas de artista em $m"
  [ "$n" -gt 0 ] || warn "Nenhum áudio em pastas de artista! Confira se é a pasta certa."
  warn_loose "$m"

  local p
  while true; do
    p=$(ask "Porta [$PORT]: " "$PORT")
    [[ "$p" =~ ^[0-9]+$ ]] && [ "$p" -ge 1024 ] && [ "$p" -le 65535 ] && break
    warn "Use um número entre 1024 e 65535."
  done

  [ -f "$ENV_FILE" ] || { [ -f .env.example ] && cp .env.example "$ENV_FILE"; }
  env_set MUSIC_PATH "$m" || return 1
  env_set PORT "$p" || return 1
  say "Salvo em $ENV_FILE"
  MUSIC_PATH="$m"; PORT="$p"

  # Rodando pela central (./lab) a rede é dela (VPN): não mexe no firewall.
  if [ -z "${LAB_MANAGED:-}" ]; then
    if command -v ufw >/dev/null && yes_no "Liberar a porta $PORT no firewall (ufw) para o celular? [S/n]: " "s"; then
      sudo ufw allow "$PORT/tcp" || warn "Não consegui liberar a porta (pode ser feito depois)."
    elif command -v firewall-cmd >/dev/null; then
      say "Firewall (firewalld): no Bazzite/Fedora Workstation as portas altas já costumam estar abertas."
      if yes_no "Liberar a porta $PORT mesmo assim? Responda s só se o celular não abrir. [s/N]: " "n"; then
        { sudo firewall-cmd --add-port="$PORT/tcp" --permanent && sudo firewall-cmd --reload; } \
          || warn "Não consegui liberar a porta (pode ser feito depois)."
      fi
    fi
  fi

  if yes_no "Iniciar agora? [S/n]: " "s"; then
    RECREATE=1   # a pasta/porta podem ter mudado: recria o container
    cmd_start
    if [ -n "${LAB_GUI:-}" ]; then
      note "Para definir o PIN, abra a aba Cofres da central."
    elif yes_no "Definir o PIN das pastas privadas agora? [s/N]: " "n"; then
      cmd_pin
    fi
  fi
}

cmd_build() {
  need_podman
  say "Construindo a imagem..."
  ensure_network
  compose build
}

cmd_start() {
  need_podman
  load_env
  [ -f "$ENV_FILE" ] || { warn "Primeiro uso: vou configurar."; cmd_setup; return; }
  # Já está no ar? Só mostra o QR: recriar o container derrubaria a música que está tocando
  # e fecharia o cofre. (Para recriar de propósito: restart ou update.)
  if is_running && [ "$RECREATE" != 1 ]; then
    say "O Radio X já está rodando."
    cmd_qr
    return 0
  fi
  [ -d "$MUSIC_PATH" ] || die "Pasta de músicas não existe: $MUSIC_PATH (rode ./radiox.sh setup; se for um HD externo, confira se ele está montado)"
  if [ "$(count_audio "$MUSIC_PATH")" -eq 0 ]; then
    warn "A pasta $MUSIC_PATH não tem nenhum áudio dentro de pastas de artista (mp3, flac, ogg, opus, m4a, wav)."
    warn_loose "$MUSIC_PATH"
    warn "A biblioteca vai subir vazia. Para trocar a pasta: ./radiox.sh setup"
    yes_no "Iniciar mesmo assim? [s/N]: " "n" || return 1
  fi
  ensure_network
  podman image exists "$IMAGE" || cmd_build
  podman rm -f "$NAME" >/dev/null 2>&1 || true
  say "Iniciando o container..."
  compose up -d >/dev/null || die "Não consegui iniciar. Rode: podman compose up (para ver o erro)"
  wait_ready || { warn "Demorou para responder. Veja: ./radiox.sh logs"; return 1; }
  say "Radio X no ar!"
  cmd_qr
}

cmd_stop() {
  need_podman
  if is_running; then podman stop "$NAME" >/dev/null && say "Parado."; else warn "O Radio X já estava parado."; fi
}
cmd_restart() { cmd_stop; RECREATE=1; cmd_start; }
cmd_update()  { cmd_build; RECREATE=1; cmd_start; }
cmd_logs()    { need_podman; podman logs -f --tail 50 "$NAME"; }

cmd_status() {
  need_podman; load_env
  if is_running; then
    say "Rodando em http://$(lan_ip):$PORT"
  else
    warn "Parado. Use: ./radiox.sh start"
  fi
}

cmd_qr() {
  need_podman; load_env
  is_running || die "O Radio X não está rodando. Use: ./radiox.sh start"
  local url="http://$(lan_ip):$PORT"
  echo
  podman exec "$NAME" python -c "import segno,sys; segno.make(sys.argv[1]).terminal(compact=True, border=2)" "$url" 2>/dev/null \
    || warn "Imagem antiga sem gerador de QR. Rode: ./radiox.sh update"
  echo
  say "Abra no celular (mesma rede Wi-Fi): $url"
  local fw; fw=$(firewall_hint "$PORT")
  [ -z "$fw" ] || printf '    \033[2mSe o celular não abrir, o firewall pode estar bloqueando:  %s\033[0m\n' "$fw"
}

cmd_pin() {
  need_podman
  is_running || die "O Radio X não está rodando."
  local a b
  read -r -s -p "Novo PIN: " a; echo
  read -r -s -p "Repita o PIN: " b; echo
  [ "${#a}" -ge 6 ] || die "Use um PIN com pelo menos 6 caracteres."
  [ "$a" = "$b" ] || die "Os PINs não conferem."
  printf '%s\n' "$a" | podman exec -i "$NAME" python -m app.pin /data || die "Não consegui salvar o PIN. Atualize a imagem do Pirata."
  say "PIN definido. Quem estava com o cofre aberto é trancado."
}

cmd_rescan() {
  need_podman
  is_running || die "O Radio X não está rodando."
  podman exec "$NAME" python -c "import urllib.request as u; u.urlopen(u.Request('http://127.0.0.1:8000/api/rescan', method='POST'))"
  say "Biblioteca atualizada."
}

cmd_autostart() {
  need_podman
  load_env
  case "$MUSIC_PATH" in
    /run/media/*|/media/*)
      warn "Suas músicas estão em $MUSIC_PATH (disco montado pelo gerenciador de arquivos)."
      warn "Esse disco só aparece depois que você entra na sessão; se o Radio X subir antes, não acha a pasta."
      warn "Para disco permanente, monte por /etc/fstab (ex.: /var/mnt/musicas, com nofail) e rode ./radiox.sh setup."
      warn "Se isso acontecer, depois de abrir a sessão basta rodar: ./radiox.sh start" ;;
  esac
  say "Ligando o início automático com o PC..."
  loginctl enable-linger "${USER:-$(id -un)}"
  systemctl --user enable --now podman-restart.service
  say "Pronto: o Radio X volta sozinho quando o PC ligar."
}

cmd_help() {
  cat <<H
Radio X - uso: ./radiox.sh [comando]

  (sem comando)  configura na 1ª vez; depois inicia (ou, se já está no ar, só mostra o QR)
  setup          configura pasta de músicas e porta     (também: configurar, pasta)
  start          inicia e mostra o QR code (não mexe se já estiver rodando)
  stop           para
  restart        recria o container (aplica mudanças do .env)
  update         reconstrói a imagem (após mudar o código) e reinicia
  qr             mostra o QR code / endereço para o celular
  pin            define o PIN das pastas privadas
  rescan         atualiza a biblioteca (pastas novas)   (também: reindexar)
  status         mostra se está rodando
  logs           acompanha os logs
  autostart      inicia junto com o PC
H
}

case "${1:-start}" in
  setup|configurar|pasta) cmd_setup ;;
  start|up|iniciar) cmd_start ;;
  stop|down|parar) cmd_stop ;;
  restart|reiniciar) cmd_restart ;;
  update|rebuild|atualizar) cmd_update ;;
  qr) cmd_qr ;;
  pin) cmd_pin ;;
  rescan|reindexar) cmd_rescan ;;
  status) cmd_status ;;
  logs) cmd_logs ;;
  autostart) cmd_autostart ;;
  help|ajuda|-h|--help) cmd_help ;;
  *) cmd_help; exit 1 ;;
esac
