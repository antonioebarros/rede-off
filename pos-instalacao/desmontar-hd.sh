#!/usr/bin/env bash
# ==============================================================================
# desmontar-hd.sh: Desmonta /media/andb/hd2 e fecha o volume LUKS com segurança
# ==============================================================================
set -euo pipefail

MAPPER_NAME="luks-hd2"
MOUNT_POINT="/media/andb/hd2"

# Cores
if [ -t 1 ]; then
  B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; Z=$'\e[0m'
else
  B=; G=; Y=; R=; Z=
fi

# 1. Desmonta o ponto de montagem
if mountpoint -q "$MOUNT_POINT"; then
  printf 'Desmontando %s...\n' "$MOUNT_POINT"
  sudo umount "$MOUNT_POINT"
  printf '%s✔ %s desmontado com sucesso.%s\n' "$G" "$MOUNT_POINT" "$Z"
else
  printf '%sℹ %s não estava montado.%s\n' "$Y" "$MOUNT_POINT" "$Z"
fi

# 2. Fecha o volume criptografado
if [ -e "/dev/mapper/$MAPPER_NAME" ]; then
  printf 'Fechando volume criptográfico /dev/mapper/%s...\n' "$MAPPER_NAME"
  sudo cryptsetup luksClose "$MAPPER_NAME"
  printf '%s✔ Volume fechado e protegido com sucesso. O HD pode ser desconectado em segurança.%s\n' "$G" "$Z"
else
  printf '%sℹ O volume /dev/mapper/%s já está fechado.%s\n' "$Y" "$MAPPER_NAME" "$Z"
fi
