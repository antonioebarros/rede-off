#!/usr/bin/env bash
# ==============================================================================
# montar-hd.sh: Abre o volume LUKS e monta em /media/andb/hd2
# Ponto de montagem padronizado e automático (apenas pede a senha do LUKS)
# ==============================================================================
set -euo pipefail

MAPPER_NAME="luks-hd2"
MOUNT_POINT="/media/andb/hd2"
KNOWN_UUID="20ffe2dd-6984-48ed-8f5d-9f5195068ee8"

# Cores
if [ -t 1 ]; then
  B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; Z=$'\e[0m'
else
  B=; G=; Y=; R=; Z=
fi

# 1. Se já estiver montado, avisa e sai
if mountpoint -q "$MOUNT_POINT"; then
  printf '%sℹ O HD já está montado em: %s%s%s\n' "$G" "$B" "$MOUNT_POINT" "$Z"
  exit 0
fi

# 2. Localiza a partição criptografada pelo UUID conhecido ou auto-detecção
DEV=""
if [ -e "/dev/disk/by-uuid/$KNOWN_UUID" ]; then
  DEV="/dev/disk/by-uuid/$KNOWN_UUID"
else
  # Tenta auto-detectar partição crypto_LUKS que não seja a do sistema (/ ou /boot)
  for d in $(lsblk -lno PATH,FSTYPE 2>/dev/null | awk '$2=="crypto_LUKS"{print $1}'); do
    # Ignora partições que contêm a raiz do sistema
    if ! lsblk -no MOUNTPOINTS "$d" 2>/dev/null | grep -qE '^/(boot|$|home)'; then
      DEV="$d"
      break
    fi
  done
fi

if [ -z "$DEV" ]; then
  printf '%s✗ Não encontrei o HD criptografado. Verifique se o cabo está conectado.%s\n' "$R" "$Z" >&2
  exit 1
fi

# 3. Abre o volume seguro com cryptsetup se ainda não estiver aberto
if [ ! -e "/dev/mapper/$MAPPER_NAME" ]; then
  printf '%s🔐 Digite a senha para descriptografar o HD (%s):%s\n' "$B" "$DEV" "$Z"
  sudo cryptsetup luksOpen "$DEV" "$MAPPER_NAME"
  printf '%s✔ Volume /dev/mapper/%s aberto com sucesso.%s\n' "$G" "$MAPPER_NAME" "$Z"
else
  printf '%sℹ Volume /dev/mapper/%s já estava aberto.%s\n' "$Y" "$MAPPER_NAME" "$Z"
fi

# 4. Cria a pasta e monta
sudo mkdir -p "$MOUNT_POINT"
sudo mount "/dev/mapper/$MAPPER_NAME" "$MOUNT_POINT"
REAL_USER="${SUDO_USER:-$USER}"
sudo chown -R "$REAL_USER:$REAL_USER" "$MOUNT_POINT" 2>/dev/null || true
printf '%s✔ HD montado com sucesso em: %s%s%s\n' "$G" "$B" "$MOUNT_POINT" "$Z"
