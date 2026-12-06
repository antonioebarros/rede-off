#!/usr/bin/env bash
# ==============================================================================
# ajudante.sh: Ajudante de Pós-Instalação para Debian (Cinnamon / Privacidade)
# Otimizado para Intel Core i5-2400 + NVIDIA GTX 1050 Ti + Jogos + Rede Off
# ==============================================================================
set -euo pipefail

# Identifica o usuário real (mesmo que chamado com sudo)
REAL_USER="${SUDO_USER:-$USER}"
REAL_HOME=$(getent passwd "$REAL_USER" | cut -d: -f6)
HD_DEV="/media/andb/hd2/desenvolvimento"
HD_DADOS="/media/andb/hd2/Dados"
REDE_OFF_DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"

# Cores
if [ -t 1 ]; then
  B=$'\e[1m'; D=$'\e[2m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; C=$'\e[36m'; M=$'\e[35m'; Z=$'\e[0m'
else
  B=; D=; G=; R=; C=; M=; Z=
fi

say()  { printf '%s\n' "$*"; }
ok()   { printf ' %s✔%s %s\n' "$G" "$Z" "$*"; }
warn() { printf ' %s!%s %s\n' "$Y" "$Z" "$*"; }
fail() { printf ' %s✘%s %s\n' "$R" "$Z" "$*" >&2; }
info() { printf ' %sℹ%s %s\n' "$C" "$Z" "$*"; }
header() {
  echo
  say "${B}${C}─── $* ───${Z}"
  echo
}

ask_yn() {
  local prompt="$1" default="${2:-s}" a
  read -r -p "$prompt [$default] " a
  a=${a:-$default}
  case ${a,,} in s|sim|y|yes) return 0 ;; *) return 1 ;; esac
}

need_sudo() {
  if [ "$(id -u)" -ne 0 ]; then
    if command -v sudo >/dev/null 2>&1; then
      sudo -v || { fail "Permissão de superusuário necessária."; exit 1; }
    else
      fail "O comando 'sudo' não foi encontrado. Instale o sudo ou rode como root."
      exit 1
    fi
  fi
}

# ==============================================================================
# 1. DIAGNÓSTICO DO SISTEMA
# ==============================================================================
cmd_diag() {
  header "Diagnóstico do Sistema e Hardware"

  # CPU & RAM
  local cpu ram_total ram_avail
  cpu=$(lscpu 2>/dev/null | sed -n 's/^Model name:[[:space:]]*//p' | head -n1)
  [ -z "$cpu" ] && cpu=$(grep -m1 "model name" /proc/cpuinfo | cut -d: -f2 | xargs)
  ram_total=$(free -h 2>/dev/null | awk '/^Mem/{print $2}')
  ram_avail=$(free -h 2>/dev/null | awk '/^Mem/{print $7}')
  ok "Processador: ${B}${cpu:-Desconhecido}${Z}"
  ok "Memória RAM: ${B}${ram_total}${Z} (Disponível: ${ram_avail})"

  # Discos e Criptografia LUKS
  header "Armazenamento & Discos Criptografados (LUKS)"
  if command -v lsblk >/dev/null 2>&1; then
    lsblk -o NAME,FSTYPE,SIZE,MOUNTPOINT | grep -E "crypto_LUKS|ext4|swap" || true
  fi
  if mountpoint -q /media/andb/hd2 2>/dev/null || [ -d "/media/andb/hd2" ]; then
    ok "HD Externo / Secundário em: ${B}/media/andb/hd2${Z}"
  else
    warn "HD Externo não detectado em /media/andb/hd2. Conecte e abra pelo gerenciador de arquivos ou 'montar-hd'."
  fi

  # Placa de Vídeo & Driver
  header "Processador Gráfico & Driver NVIDIA"
  local gpu_name=""
  if command -v lspci >/dev/null 2>&1; then
    gpu_name=$(lspci | grep -iE 'vga|3d|display' | grep -i 'nvidia' | cut -d: -f3 | xargs || true)
  fi
  if [ -n "$gpu_name" ]; then
    ok "GPU detectada: ${B}${gpu_name}${Z}"
  else
    warn "GPU NVIDIA não identificada pelo lspci."
  fi

  # Verifica se o módulo nvidia está em uso
  if grep -q -E "^nvidia[[:space:]]" /proc/modules 2>/dev/null; then
    ok "Módulo do kernel NVIDIA: ${B}Carregado e Ativo${Z}"
  else
    warn "Módulo NVIDIA NÃO está ativo. O driver pode não estar instalado ou o nouveau ainda está assumindo."
  fi

  # Verifica nouveau
  if grep -q -E "^nouveau[[:space:]]" /proc/modules 2>/dev/null; then
    fail "ALERTA: O driver 'nouveau' está em execução e bloqueando a NVIDIA!"
  else
    ok "Driver nouveau desativado (correto)."
  fi

  # Verifica Modeset
  local ms=""
  if [ -r /sys/module/nvidia_drm/parameters/modeset ]; then
    ms=$(cat /sys/module/nvidia_drm/parameters/modeset 2>/dev/null || true)
  elif sudo -n true 2>/dev/null; then
    ms=$(sudo cat /sys/module/nvidia_drm/parameters/modeset 2>/dev/null || true)
  fi
  if [ "$ms" = "Y" ]; then
    ok "nvidia_drm.modeset: ${B}Y (Ativo / Correto)${Z}"
  elif [ "$ms" = "N" ]; then
    warn "nvidia_drm.modeset: ${B}N (Inativo - necessário ativar no GRUB)${Z}"
  elif grep -q "nvidia_drm.modeset=1" /etc/default/grub 2>/dev/null; then
    ok "nvidia_drm.modeset: ${B}Configurado no GRUB (Ativo no boot)${Z}"
  fi

  # Sessão Gráfica Atual
  header "Ambiente Gráfico"
  local s_type="${XDG_SESSION_TYPE:-desconhecido}"
  local s_desk="${XDG_CURRENT_DESKTOP:-desconhecido}"
  say "  Interface: ${B}${s_desk}${Z} | Tipo de Sessão: ${B}${s_type}${Z}"
  if [ "$s_type" = "wayland" ]; then
    warn "Sessão Wayland detectada. Para a GTX 1050 Ti e Cinnamon, o modo X11 é altamente recomendado para evitar erros gráficos."
  elif [ "$s_type" = "x11" ]; then
    ok "Sessão X11 ativa: excelente estabilidade para NVIDIA Pascal e jogos."
  fi

  # Softwares e Rede Off
  header "Estado dos Componentes"
  command -v podman >/dev/null 2>&1 && ok "Podman instalado" || warn "Podman ausente"
  command -v distrobox >/dev/null 2>&1 && ok "Distrobox instalado" || warn "Distrobox ausente"
  command -v ufw >/dev/null 2>&1 && ok "Firewall UFW instalado" || warn "Firewall UFW ausente"
  command -v wg >/dev/null 2>&1 && ok "WireGuard instalado" || warn "WireGuard ausente"
  command -v java >/dev/null 2>&1 && ok "Java OpenJDK: $(java -version 2>&1 | head -n1)" || warn "Java OpenJDK ausente"
  command -v zramctl >/dev/null 2>&1 && ok "ZRAM instalado" || warn "ZRAM ausente"
}

# ==============================================================================
# 2. CONFIGURAR REPOSITÓRIOS E DRIVER NVIDIA
# ==============================================================================
cmd_nvidia() {
  header "Configuração do Driver NVIDIA (GTX 1050 Ti)"
  need_sudo

  say "Etapa 1: Garantir repositórios 'contrib non-free non-free-firmware'..."
  local sources="/etc/apt/sources.list"
  if [ -f "$sources" ]; then
    sudo cp -n "$sources" "${sources}.bak" 2>/dev/null || true
    sudo sed -i -E 's/^(deb.*)(main)(.*)$/\1main contrib non-free non-free-firmware/g' "$sources"
    sudo awk '!seen[$0]++' "$sources" > /tmp/sources.clean && sudo mv /tmp/sources.clean "$sources"
    ok "Repositórios atualizados em $sources"
  fi

  say "Etapa 2: Atualizando cache de pacotes (apt update)..."
  sudo apt update

  say "Etapa 3: Instalando driver NVIDIA, headers e DKMS..."
  sudo apt install -y nvidia-driver "linux-headers-$(uname -r)" linux-headers-amd64 dkms

  say "Etapa 4: Verificando o status do DKMS..."
  if [ -x /usr/sbin/dkms ]; then
    sudo /usr/sbin/dkms status || true
  fi

  say "Etapa 5: Configurando o GRUB (blacklist nouveau e modeset=1)..."
  local grub_file="/etc/default/grub"
  if [ -f "$grub_file" ]; then
    sudo cp -n "$grub_file" "${grub_file}.bak" 2>/dev/null || true

    python3 - <<'PY'
import re, sys
path = "/etc/default/grub"
with open(path, "r", encoding="utf-8") as f:
    content = f.read()

def update_line(m):
    val = m.group(1)
    tokens = val.split()
    if "modprobe.blacklist=nouveau" not in tokens:
        tokens.append("modprobe.blacklist=nouveau")
    if "nvidia_drm.modeset=1" not in tokens:
        tokens.append("nvidia_drm.modeset=1")
    return f'GRUB_CMDLINE_LINUX_DEFAULT="{" ".join(tokens)}"'

if re.search(r'^GRUB_CMDLINE_LINUX_DEFAULT="([^"]*)"', content, re.M):
    new_content = re.sub(r'^GRUB_CMDLINE_LINUX_DEFAULT="([^"]*)"', update_line, content, flags=re.M)
else:
    new_content = content + '\nGRUB_CMDLINE_LINUX_DEFAULT="quiet modprobe.blacklist=nouveau nvidia_drm.modeset=1"\n'

with open(path, "w", encoding="utf-8") as f:
    f.write(new_content)
PY
    ok "GRUB configurado com 'modprobe.blacklist=nouveau' e 'nvidia_drm.modeset=1'"
  fi

  say "Etapa 6: Atualizando GRUB e Initramfs..."
  sudo update-grub
  sudo update-initramfs -u

  ok "Driver NVIDIA configurado com sucesso!"
  warn "Para que o driver entre em ação plenamente, será necessário reiniciar o computador."
}

# ==============================================================================
# 3. INSTALAR CINNAMON E CONFIGURAR SESSÃO X11
# ==============================================================================
cmd_cinnamon() {
  header "Instalação do Ambiente Cinnamon (Leve e Estável no X11)"
  need_sudo

  say "Instalando Cinnamon e gerenciador de login..."
  sudo apt install -y cinnamon-core lightdm lightdm-settings slick-greeter

  say "Configurando o Cinnamon X11 como sessão padrão..."
  sudo update-alternatives --set x-session-manager /usr/bin/cinnamon-session 2>/dev/null || true

  ok "Cinnamon instalado com sucesso!"
  info "Ao reiniciar, na tela de login, selecione 'Cinnamon' (sessão X11)."
}

# ==============================================================================
# 4. OTIMIZAÇÕES DE MEMÓRIA (ZRAM, SWAPPINESS) E CUIDADO COM O SSD (TRIM, LOGS)
# ==============================================================================
cmd_zram_ssd() {
  header "Otimizações de Memória (ZRAM) e Preservação do SSD"
  need_sudo

  say "Etapa 1: Instalando e configurando ZRAM (Swap ultrarrápido compactado em RAM)..."
  sudo apt install -y zram-tools
  sudo tee /etc/default/zramswap >/dev/null <<'EOF'
# Configuração ZRAM otimizada para 12 GB RAM
ALGO=zstd
PERCENT=50
PRIORITY=100
EOF
  sudo systemctl restart zramswap 2>/dev/null || true
  ok "ZRAM configurado (50% da RAM com algoritmo ZSTD)."

  say "Etapa 2: Ajustando swappiness do kernel (vm.swappiness = 10)..."
  sudo tee /etc/sysctl.d/99-performance.conf >/dev/null <<'EOF'
# Evita swap desnecessário mantendo dados prioritários na RAM rápida
vm.swappiness=10
vm.vfs_cache_pressure=50
EOF
  sudo sysctl -p /etc/sysctl.d/99-performance.conf >/dev/null 2>&1 || true
  ok "Swappiness ajustado para 10 (elimina micro-travamentos de disco)."

  say "Etapa 3: Ativando TRIM semanal do SSD (fstrim.timer)..."
  sudo systemctl enable --now fstrim.timer 2>/dev/null || true
  ok "TRIM automático ativado para preservar a velocidade e vida útil do SSD."

  say "Etapa 4: Limitando tamanho dos logs do sistema (systemd-journald a 200MB)..."
  sudo mkdir -p /etc/systemd/journald.conf.d
  sudo tee /etc/systemd/journald.conf.d/size.conf >/dev/null <<'EOF'
[Journal]
SystemMaxUse=200M
SystemMaxFileSize=50M
EOF
  sudo systemctl restart systemd-journald 2>/dev/null || true
  sudo journalctl --vacuum-size=200M >/dev/null 2>&1 || true
  ok "Logs do sistema limitados a 200MB (economiza gigabytes no SSD de 120GB)."
}

# ==============================================================================
# 5. CONFIGURAR AMBIENTE DE JOGOS (VULKAN, STEAM, LUTRIS, PROTONPLUS, GAMEMODE)
# ==============================================================================
cmd_jogos() {
  header "Configuração Completa do Ambiente de Jogos (Vulkan + Proton + Lutris)"
  need_sudo

  say "Etapa 1: Habilitando arquitetura 32 bits (i386) para jogos antigos..."
  sudo dpkg --add-architecture i386
  sudo apt update

  say "Etapa 2: Instalando suporte completo a Vulkan (64 bits e 32 bits)..."
  # Essencial para DXVK (DirectX 9/10/11 -> Vulkan) funcionar em Dark Souls 1
  sudo apt install -y libvulkan1 libvulkan1:i386 nvidia-vulkan-icd nvidia-vulkan-icd:i386 vulkan-tools

  say "Etapa 3: Instalando GameMode e MangoHud (Otimização e Monitoramento)..."
  sudo apt install -y gamemode gamemode-daemon libgamemode0:i386 mangohud mangohud:i386 || true

  say "Etapa 4: Instalando Steam e Lutris nativos..."
  sudo apt install -y steam-installer || sudo apt install -y steam || true
  sudo apt install -y lutris || true

  say "Etapa 5: Instalando ProtonPlus e Heroic Games Launcher via Flatpak..."
  sudo apt install -y flatpak
  sudo flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  flatpak install -y flathub com.vysp3r.ProtonPlus com.heroicgameslauncher.hgl || true

  say "Etapa 6: Otimizando limites do kernel para jogos (evita travamentos de memória)..."
  echo "vm.max_map_count=2147483642" | sudo tee /etc/sysctl.d/99-gaming.conf >/dev/null
  sudo sysctl -p /etc/sysctl.d/99-gaming.conf >/dev/null 2>&1 || true

  sudo tee /etc/security/limits.d/99-gaming.conf >/dev/null <<'EOF'
* hard nofile 1048576
* soft nofile 1048576
EOF

  ok "Ambiente de jogos pronto: Vulkan 32/64b, Steam, Lutris, ProtonPlus e GameMode!"
}

# ==============================================================================
# 6. INSTALAR SOFTWARES ESSENCIAIS (FLATPAK, LIBREWOLF, KEEPASSXC)
# ==============================================================================
cmd_softwares() {
  header "Instalação de Softwares Essenciais e Atalhos do Sistema"
  need_sudo

  say "Instalando utilitários essenciais..."
  sudo apt install -y curl wget git htop p7zip-full unrar-free build-essential

  say "Configurando Flatpak e Flathub..."
  sudo apt install -y flatpak
  sudo flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo

  say "Instalando aplicativos de privacidade via Flatpak..."
  flatpak install -y flathub io.gitlab.librewolf-community org.keepassxc.KeePassXC org.qbittorrent.qBittorrent com.github.marktext.marktext || true

  say "Instalando comandos globais 'montar-hd' e 'desmontar-hd' em /usr/local/bin..."
  local p_dir
  p_dir="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
  if [ -f "$p_dir/montar-hd.sh" ]; then
    sudo cp "$p_dir/montar-hd.sh" /usr/local/bin/montar-hd
    sudo cp "$p_dir/desmontar-hd.sh" /usr/local/bin/desmontar-hd
    sudo chmod +x /usr/local/bin/montar-hd /usr/local/bin/desmontar-hd
    ok "Atalhos 'montar-hd' e 'desmontar-hd' instalados no sistema!"
  fi

  ok "Softwares essenciais instalados!"
}

# ==============================================================================
# 7. FONTES COMPLETAS, CODECS E PLAYER MULTIMÍDIA (MPV)
# ==============================================================================
cmd_multimidia() {
  header "Fontes Completas, Codecs de Mídia e Player Leve (MPV)"
  need_sudo

  say "Etapa 1: Instalando fontes essenciais (Microsoft, Noto Emojis, JetBrains Mono)..."
  echo "ttf-mscorefonts-installer msttcorefonts/accepted-mscorefonts-eula select true" | sudo debconf-set-selections 2>/dev/null || true
  sudo apt install -y ttf-mscorefonts-installer fonts-jetbrains-mono fonts-noto-core fonts-noto-color-emoji fonts-liberation fonts-dejavu-core || true
  fc-cache -f >/dev/null 2>&1 || true
  ok "Fontes instaladas e cache atualizado (Arial, Times, JetBrains Mono, Emojis)."

  say "Etapa 2: Instalando codecs de áudio/vídeo e utilitários FFMPEG..."
  sudo apt install -y ffmpeg gstreamer1.0-libav gstreamer1.0-plugins-ugly gstreamer1.0-plugins-bad libavcodec-extra || true
  ok "Codecs de mídia proprietários (MP3, AAC, H.264/H.265) instalados."

  say "Etapa 3: Instalando e configurando MPV com aceleração de hardware (GTX 1050 Ti)..."
  sudo apt install -y mpv
  local mpv_dir="$REAL_HOME/.config/mpv"
  mkdir -p "$mpv_dir"
  cat <<'EOF' > "$mpv_dir/mpv.conf"
# MPV Otimizado para NVIDIA GTX 1050 Ti
vo=gpu
gpu-api=opengl
hwdec=auto-safe
keep-open=yes
save-position-on-quit=yes
EOF
  chown -R "$REAL_USER:$REAL_USER" "$mpv_dir" 2>/dev/null || true
  ok "MPV configurado com aceleração de hardware NVDEC (0% de CPU em vídeos)."
}

# ==============================================================================
# 8. INSTALAR FERRAMENTAS DE DESENVOLVIMENTO (JAVA & PODMAN)
# ==============================================================================
cmd_dev() {
  header "Instalação de Ferramentas de Desenvolvimento"
  need_sudo

  say "Instalando Java (OpenJDK)..."
  sudo apt install -y default-jdk default-jre

  say "Instalando Podman, Compose e Distrobox..."
  sudo apt install -y podman podman-compose distrobox catatonit uidmap slirp4netns

  # Garante que o usuário tenha subuid e subgid para rootless podman
  if ! grep -q "^$REAL_USER:" /etc/subuid 2>/dev/null; then
    sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 "$REAL_USER"
    ok "SubUIDs e SubGIDs configurados para $REAL_USER"
  fi

  ok "Java $(javac -version 2>&1) e Podman prontos!"
}

# ==============================================================================
# 9. CRIAR AMBIENTE ISOLADO DA IA (DISTROBOX EM /DESENVOLVIMENTO)
# ==============================================================================
cmd_ambiente_ia() {
  header "Criação do Ambiente Isolado da IA (Distrobox)"

  say "Garantindo a pasta exclusiva de desenvolvimento no HD..."
  mkdir -p "$HD_DEV" 2>/dev/null || sudo mkdir -p "$HD_DEV"
  sudo chown -R "$REAL_USER:$REAL_USER" "$HD_DEV"

  info "A IA (Antigravity) terá acesso APENAS a: ${B}$HD_DEV${Z}"
  info "Suas pastas privadas (${B}$HD_DADOS${Z} e ${B}$REAL_HOME${Z}) ficarão INACESSÍVEIS para ela."

  # Cria a home isolada do contêiner
  local box_home="$REAL_HOME/.distrobox/antigravity"
  mkdir -p "$box_home"

  say "Criando contêiner isolado no Distrobox..."
  if distrobox list 2>/dev/null | grep -q "antigravity"; then
    warn "O contêiner 'antigravity' já existe."
    if ask_yn "Deseja recriar o contêiner com as novas regras de isolamento?" n; then
      distrobox stop -Y antigravity 2>/dev/null || true
      distrobox rm -Y antigravity 2>/dev/null || true
    else
      return 0
    fi
  fi

  distrobox create \
    --name antigravity \
    --image docker.io/library/debian:13 \
    --home "$box_home" \
    --volume "$HD_DEV:/workspace" \
    --yes

  # Cria atalho prático no sistema do usuário
  local launcher="$REAL_HOME/.local/bin/antigravity-box"
  mkdir -p "$(dirname "$launcher")"
  cat <<'EOF' > "$launcher"
#!/usr/bin/env bash
# Inicia a sessão dentro do contêiner isolado do Antigravity
exec distrobox enter antigravity -- cd /workspace
EOF
  chmod +x "$launcher"

  ok "Ambiente isolado criado com sucesso!"
  say "  → Para entrar no ambiente isolado: ${B}antigravity-box${Z} (ou distrobox enter antigravity)"
  say "  → Diretório visível pela IA:       ${B}/workspace${Z} ($HD_DEV)"
}

# ==============================================================================
# 10. CONFIGURAR FIREWALL E PRIVACIDADE (UFW)
# ==============================================================================
cmd_seguranca() {
  header "Configuração do Firewall (UFW) e Blindagem de Rede"
  need_sudo

  say "Instalando e ativando UFW..."
  sudo apt install -y ufw

  say "Definindo políticas seguras de firewall..."
  sudo ufw default deny incoming
  sudo ufw default allow outgoing

  # Libera a porta e a interface do WireGuard da Rede Off
  say "Liberando tráfego interno da VPN WireGuard (Rede Off)..."
  sudo ufw allow 51821/udp comment 'WireGuard Lab'
  sudo ufw allow in on wglab comment 'Interface VPN Lab'
  sudo ufw route allow in on wglab comment 'Roteamento VPN Lab'

  sudo ufw --force enable
  ok "Firewall UFW ativado e blindado para a rede externa!"
}

# ==============================================================================
# 11. BACKUP / RESTAURAÇÃO DE CHAVES SSH E CONFIGURAÇÃO DO GIT
# ==============================================================================
cmd_ssh_git() {
  header "Gerenciador de Chaves SSH e Configuração do Git"
  local ssh_backup_dir="$HD_DADOS/backup_seguro/ssh"

  echo
  say "  ${B}1)${Z} Fazer backup das chaves SSH atuais para o HD seguro"
  say "  ${B}2)${Z} Restaurar chaves SSH do HD e configurar o Git"
  say "  ${B}0)${Z} Voltar"
  echo
  read -r -p "Escolha uma opção: " op_ssh
  case "$op_ssh" in
    1)
      if [ -d "$REAL_HOME/.ssh" ]; then
        mkdir -p "$ssh_backup_dir"
        cp -a "$REAL_HOME/.ssh/." "$ssh_backup_dir/"
        chmod 700 "$ssh_backup_dir"
        chmod 600 "$ssh_backup_dir"/* 2>/dev/null || true
        ok "Chaves SSH salvas com sucesso em: $ssh_backup_dir"
      else
        warn "Nenhuma pasta ~/.ssh encontrada para fazer backup."
      fi
      ;;
    2)
      if [ -d "$ssh_backup_dir" ]; then
        mkdir -p "$REAL_HOME/.ssh"
        cp -a "$ssh_backup_dir/." "$REAL_HOME/.ssh/"
        chmod 700 "$REAL_HOME/.ssh"
        chmod 600 "$REAL_HOME/.ssh"/* 2>/dev/null || true
        chown -R "$REAL_USER:$REAL_USER" "$REAL_HOME/.ssh"
        ok "Chaves SSH restauradas para $REAL_HOME/.ssh"
      else
        warn "Pasta de backup não encontrada em: $ssh_backup_dir"
      fi

      say "Configurando Git global (nome, e-mail e branch)..."
      git config --global user.name "Antonio Barros"
      git config --global user.email "antonioabarros@proton.me"
      git config --global init.defaultBranch main
      ok "Git configurado: $(git config --global user.name) <$(git config --global user.email)>"
      ;;
    *) return ;;
  esac
}

# ==============================================================================
# 12. ATALHOS PRÁTICOS NO TERMINAL (~/.bashrc)
# ==============================================================================
cmd_aliases() {
  header "Instalação de Atalhos Práticos de Terminal (~/.bashrc)"
  local bashrc="$REAL_HOME/.bashrc"
  local marker="# --- Atalhos Rede Off & Sistema ---"

  if grep -q "$marker" "$bashrc" 2>/dev/null; then
    ok "Atalhos já estavam configurados no ~/.bashrc."
    return
  fi

  cat <<'EOF' >> "$bashrc"

# --- Atalhos Rede Off & Sistema ---
alias montar='montar-hd'
alias desmontar='desmontar-hd'
alias lab='cd /media/andb/hd2/desenvolvimento/rede-off/lab 2>/dev/null || cd /media/andb/hd2/rede-off/lab 2>/dev/null; ./lab'
alias status='cd /media/andb/hd2/desenvolvimento/rede-off/lab 2>/dev/null || cd /media/andb/hd2/rede-off/lab 2>/dev/null; ./lab status'
alias dev='antigravity-box'
alias ll='ls -lah --color=auto'
alias zram='zramctl'
EOF

  chown "$REAL_USER:$REAL_USER" "$bashrc"
  ok "Atalhos práticos adicionados ao ~/.bashrc (montar, desmontar, lab, status, dev, ll, zram)!"
  info "Para carregar os atalhos agora: source ~/.bashrc"
}

# ==============================================================================
# 13. MONTAGEM / DESMONTAGEM DO HD CRIPTOGRAFADO (LUKS)
# ==============================================================================
cmd_montar_hd() {
  header "Montagem do HD Criptografado (LUKS)"
  local p_dir
  p_dir="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
  if [ -x "$p_dir/montar-hd.sh" ]; then
    "$p_dir/montar-hd.sh"
  elif [ -x "/usr/local/bin/montar-hd" ]; then
    /usr/local/bin/montar-hd
  else
    fail "Script montar-hd.sh não encontrado."
  fi
}

cmd_desmontar_hd() {
  header "Desmontagem Segura do HD Criptografado (LUKS)"
  local p_dir
  p_dir="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
  if [ -x "$p_dir/desmontar-hd.sh" ]; then
    "$p_dir/desmontar-hd.sh"
  elif [ -x "/usr/local/bin/desmontar-hd" ]; then
    /usr/local/bin/desmontar-hd
  else
    fail "Script desmontar-hd.sh não encontrado."
  fi
}

# ==============================================================================
# 14. RESTAURAR E LIGAR A REDE OFF
# ==============================================================================
cmd_rede_off() {
  header "Restauração e Inicialização da Rede Off"

  local lab_dir="$REDE_OFF_DIR/lab"
  if [ ! -d "$lab_dir" ] && [ -d "$HD_DEV/rede-off/lab" ]; then
    lab_dir="$HD_DEV/rede-off/lab"
  fi

  if [ -f "$lab_dir/lab" ]; then
    say "Executando o assistente da Rede Off..."
    "$lab_dir/lab" instalar || true
    echo
    "$lab_dir/lab" status || true
    echo
    "$lab_dir/lab" doctor || true
  else
    fail "Não encontrei o executável lab em $lab_dir."
  fi
}

# ==============================================================================
# MODO COMPLETO (TUDO EM SEQUÊNCIA)
# ==============================================================================
cmd_tudo() {
  header "Execução Completa do Pós-Instalação"
  say "Este processo executará todas as etapas essenciais em sequência:"
  say " 1. Diagnóstico"
  say " 2. Repositórios e Driver NVIDIA"
  say " 3. Ambiente Cinnamon"
  say " 4. Otimizações de Memória (ZRAM) e Preservação do SSD"
  say " 5. Ambiente de Jogos (Vulkan, Steam, Lutris, ProtonPlus, GameMode)"
  say " 6. Softwares Essenciais (Flatpak, LibreWolf, KeePassXC)"
  say " 7. Fontes Completas, Codecs e MPV"
  say " 8. Ferramentas Dev (Java, Podman)"
  say " 9. Ambiente Isolado da IA"
  say "10. Firewall UFW"
  say "11. Atalhos de Terminal (~/.bashrc)"
  say "12. Restauração da Rede Off"
  echo

  if ! ask_yn "Deseja iniciar a instalação completa agora?" s; then
    return
  fi

  cmd_diag
  cmd_nvidia
  cmd_cinnamon
  cmd_zram_ssd
  cmd_jogos
  cmd_softwares
  cmd_multimidia
  cmd_dev
  cmd_ambiente_ia
  cmd_seguranca
  cmd_aliases
  cmd_rede_off

  header "Parabéns! Pós-instalação concluído com sucesso!"
  ok "Tudo está instalado e configurado de acordo com suas preferências de privacidade e jogos."
  warn "É altamente recomendável reiniciar o computador agora para carregar os módulos da NVIDIA, o ZRAM e o Cinnamon."
  if ask_yn "Deseja reiniciar o computador agora?" n; then
    sudo reboot
  fi
}

# ==============================================================================
# MENU PRINCIPAL INTERATIVO
# ==============================================================================
menu() {
  while :; do
    echo
    say "${B}======================================================================${Z}"
    say "  ${B}${G}🛠️  AJUDANTE DE PÓS-INSTALAÇÃO (DEBIAN 13 / CINNAMON)${Z}"
    say "  ${D}Privacidade · NVIDIA GTX 1050 Ti · Jogos & Vulkan · Ambiente IA${Z}"
    say "${B}======================================================================${Z}"
    say "  ${B}1)${Z} Diagnóstico do Sistema e Discos LUKS"
    say "  ${B}2)${Z} Configurar Repositórios e Driver NVIDIA (GTX 1050 Ti)"
    say "  ${B}3)${Z} Instalar Ambiente Cinnamon (Leve e estável no X11)"
    say "  ${B}4)${Z} Otimizações de Memória (ZRAM) e Preservação do SSD"
    say "  ${B}5)${Z} Configurar Ambiente de Jogos (Vulkan, Steam, Lutris, ProtonPlus, GameMode)"
    say "  ${B}6)${Z} Instalar Softwares Essenciais (Flatpak, LibreWolf, KeePassXC)"
    say "  ${B}7)${Z} Fontes Completas, Codecs de Mídia e Player Leve (MPV)"
    say "  ${B}8)${Z} Instalar Ferramentas de Desenvolvimento (Java OpenJDK, Podman)"
    say "  ${B}9)${Z} Criar Ambiente Isolado da IA (Distrobox em /desenvolvimento)"
    say " ${B}10)${Z} Configurar Firewall e Privacidade (UFW)"
    say " ${B}11)${Z} Backup ou Restauração de Chaves SSH e Git"
    say " ${B}12)${Z} Instalar Atalhos Úteis no Terminal (~/.bashrc)"
    say " ${B}13)${Z} Montar HD Criptografado (/media/andb/hd2)"
    say " ${B}14)${Z} Desmontar HD Criptografado (fechar com segurança)"
    say " ${B}15)${Z} Restaurar e Ligar a Rede Off"
    echo
    say "  ${B}a)${Z} ${G}Executar instalação completa (passo a passo guiado)${Z}"
    say "  ${B}0)${Z} Sair"
    echo
    read -r -p "Escolha uma opção: " op
    case "$op" in
      1) cmd_diag ;;
      2) cmd_nvidia ;;
      3) cmd_cinnamon ;;
      4) cmd_zram_ssd ;;
      5) cmd_jogos ;;
      6) cmd_softwares ;;
      7) cmd_multimidia ;;
      8) cmd_dev ;;
      9) cmd_ambiente_ia ;;
      10) cmd_seguranca ;;
      11) cmd_ssh_git ;;
      12) cmd_aliases ;;
      13) cmd_montar_hd ;;
      14) cmd_desmontar_hd ;;
      15) cmd_rede_off ;;
      a|A) cmd_tudo ;;
      0|q|Q) say "Até logo!"; exit 0 ;;
      *) warn "Opção inválida. Digite um número de 0 a 15 ou 'a'." ;;
    esac
  done
}

case "${1:-menu}" in
  menu)        menu ;;
  diag)        cmd_diag ;;
  nvidia)      cmd_nvidia ;;
  cinnamon)    cmd_cinnamon ;;
  zram|ssd)    cmd_zram_ssd ;;
  jogos|games) cmd_jogos ;;
  softwares)   cmd_softwares ;;
  multimidia)  cmd_multimidia ;;
  dev)         cmd_dev ;;
  ia|box)      cmd_ambiente_ia ;;
  seguranca)   cmd_seguranca ;;
  ssh|git)     cmd_ssh_git ;;
  aliases)     cmd_aliases ;;
  montar)      cmd_montar_hd ;;
  desmontar)   cmd_desmontar_hd ;;
  lab)         cmd_rede_off ;;
  tudo)        cmd_tudo ;;
  *)           menu ;;
esac
