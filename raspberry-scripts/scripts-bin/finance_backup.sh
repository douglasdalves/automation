#!/bin/bash

set -Eeuo pipefail

TELEGRAM_CONFIG_FILE="${TELEGRAM_CONFIG_FILE:-/usr/local/bin/telegram.conf}"
if [ -f "$TELEGRAM_CONFIG_FILE" ]; then
  # shellcheck source=/dev/null
  source "$TELEGRAM_CONFIG_FILE"
fi

send_failure_notification() {
  local status="$1"

  # A falha ao avisar o Telegram nunca deve ocultar o erro do backup.
  if ! command -v curl >/dev/null 2>&1 || [ -z "${BOT_TOKEN:-}" ] || [ -z "${CHAT_ID:-}" ]; then
    return 0
  fi

  curl --max-time 15 -sS -X POST "https://api.telegram.org/bot${BOT_TOKEN}/sendMessage" \
    -d "chat_id=${CHAT_ID}" \
    --data-urlencode "text=❌ Backup financeiro falhou (codigo ${status}). Veja /var/log/finance-backup.log." \
    >/dev/null 2>&1 || true
}

cleanup() {
  if [ -n "${CONTAINER_NAME:-}" ] && [ -n "${CONTAINER_SNAPSHOT:-}" ]; then
    docker exec "$CONTAINER_NAME" rm -f "$CONTAINER_SNAPSHOT" >/dev/null 2>&1 || true
  fi
  rm -f "${LOCAL_SNAPSHOT:-}" "${ARCHIVE:-}" || true
}

on_exit() {
  local status=$?
  cleanup

  if [ "$status" -ne 0 ]; then
    send_failure_notification "$status"
  fi

  exit "$status"
}
trap on_exit EXIT

# Impede que uma chamada manual (MCP/Telegram) e o cron executem o mesmo
# backup ao mesmo tempo.
LOCK_FILE="${FINANCE_BACKUP_LOCK_FILE:-/var/lock/finance-backup.lock}"
if ! command -v flock >/dev/null 2>&1; then
  echo "Erro: comando nao encontrado: flock" >&2
  exit 1
fi
mkdir -p "$(dirname "$LOCK_FILE")"
exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  echo "Erro: ja existe um backup financeiro em execucao" >&2
  exit 1
fi

CONFIG_FILE="${FINANCE_BACKUP_CONFIG:-/etc/finance-backup.conf}"
if [ -f "$CONFIG_FILE" ]; then
  # shellcheck source=/dev/null
  source "$CONFIG_FILE"
fi

if [ -n "${RCLONE_CONFIG:-}" ]; then
  if [ ! -r "$RCLONE_CONFIG" ]; then
    echo "Erro: arquivo de configuracao do rclone nao encontrado ou sem permissao: $RCLONE_CONFIG" >&2
    exit 1
  fi
  export RCLONE_CONFIG
fi

CONTAINER_NAME="${CONTAINER_NAME:-dc-finance-api}"
CONTAINER_DATABASE="${CONTAINER_DATABASE:-/app/finance.db}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/finance}"
RCLONE_REMOTE="${RCLONE_REMOTE:-}"
RCLONE_PATH="${RCLONE_PATH:-homelab-backups/finance}"
RETENTION_DAYS="${RETENTION_DAYS:-60}"
# retencao de 60 dias por padrao.

if [ -z "$RCLONE_REMOTE" ]; then
  echo "Erro: RCLONE_REMOTE nao configurado em $CONFIG_FILE" >&2
  exit 1
fi

for command in docker gzip rclone; do
  if ! command -v "$command" >/dev/null 2>&1; then
    echo "Erro: comando nao encontrado: $command" >&2
    exit 1
  fi
done

RCLONE_CONFIG_FILE=$(rclone config file | tail -n 1)
echo "Configuracao do rclone: $RCLONE_CONFIG_FILE"
if ! rclone listremotes | grep -Fxq "${RCLONE_REMOTE}:"; then
  echo "Erro: remote rclone nao configurado: $RCLONE_REMOTE" >&2
  exit 1
fi

if ! docker inspect --format '{{.State.Running}}' "$CONTAINER_NAME" 2>/dev/null | grep -qx true; then
  echo "Erro: container nao esta em execucao: $CONTAINER_NAME" >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR"
DATE=$(date +%Y-%m-%d_%H-%M-%S)
CONTAINER_SNAPSHOT="/tmp/finance-backup-${DATE}.db"
LOCAL_SNAPSHOT="$BACKUP_DIR/finance-${DATE}.db"
ARCHIVE="$LOCAL_SNAPSHOT.gz"
REMOTE_TARGET="${RCLONE_REMOTE}:${RCLONE_PATH}"

echo "Criando snapshot SQLite consistente..."
docker exec -i "$CONTAINER_NAME" python3 - "$CONTAINER_DATABASE" "$CONTAINER_SNAPSHOT" <<'PY'
import sqlite3
import sys

source_path, target_path = sys.argv[1:]
with sqlite3.connect(source_path) as source:
    with sqlite3.connect(target_path) as target:
        source.backup(target)
PY

echo "Copiando snapshot para o Raspberry..."
docker cp "${CONTAINER_NAME}:${CONTAINER_SNAPSHOT}" "$LOCAL_SNAPSHOT"

if command -v sqlite3 >/dev/null 2>&1; then
  if [ "$(sqlite3 "$LOCAL_SNAPSHOT" 'PRAGMA integrity_check;')" != "ok" ]; then
    echo "Erro: integrity_check falhou" >&2
    exit 1
  fi
else
  echo "Aviso: sqlite3 nao instalado; integrity_check local ignorado" >&2
fi

gzip -9 "$LOCAL_SNAPSHOT"
echo "Enviando backup para $REMOTE_TARGET..."
REMOTE_FILE="$REMOTE_TARGET/$(basename "$ARCHIVE")"
rclone copyto "$ARCHIVE" "$REMOTE_FILE" --no-traverse
rclone lsjson --stat "$REMOTE_FILE" >/dev/null

if [[ "$RETENTION_DAYS" =~ ^[0-9]+$ ]]; then
  rclone delete "$REMOTE_TARGET" --min-age "${RETENTION_DAYS}d" --include 'finance-*.db.gz' --no-traverse
else
  echo "Aviso: RETENTION_DAYS invalido; limpeza remota ignorada" >&2
fi

echo "Backup financeiro confirmado no destino remoto: $REMOTE_FILE"
