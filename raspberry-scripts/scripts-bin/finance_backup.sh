#!/bin/bash

set -Eeuo pipefail
umask 077
ARCHIVE=''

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

on_exit() {
  local status=$?
  if [[ -n "$ARCHIVE" ]]; then rm -f -- "$ARCHIVE" || true; fi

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

for command in docker python3 rclone cmp mktemp; do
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
HELPER="$(dirname "$0")/finance_archive.py"
CONTAINER_DATA_DIR="${CONTAINER_DATA_DIR:-$(dirname "$CONTAINER_DATABASE")}"
OPTIONS=()
if [[ "${ALLOW_MISSING_JSON:-0}" == 1 ]]; then
  OPTIONS+=(--allow-missing)
fi
ARCHIVE=$(mktemp "$BACKUP_DIR/.finance-XXXXXXXX")
REMOTE_TARGET="${RCLONE_REMOTE}:${RCLONE_PATH}"
REMOTE_FILE="$REMOTE_TARGET/finance-$(date -u +%Y-%m-%d_%H-%M-%S)-${ARCHIVE##*-}.zip"

echo "Criando snapshot SQLite e validando arquivos financeiros..."
docker exec -i "$CONTAINER_NAME" python3 - create "$CONTAINER_DATABASE" "$CONTAINER_DATA_DIR" "${OPTIONS[@]}" < "$HELPER" > "$ARCHIVE"
python3 "$HELPER" verify "$ARCHIVE"
echo "Enviando backup para $REMOTE_TARGET..."
rclone copyto "$ARCHIVE" "$REMOTE_FILE" --no-traverse --immutable
rclone cat "$REMOTE_FILE" | cmp - "$ARCHIVE"
mv -fT "$ARCHIVE" "$BACKUP_DIR/finance-latest.zip"
ARCHIVE=""

if [[ "$RETENTION_DAYS" =~ ^[1-9][0-9]*$ ]]; then
  rclone delete "$REMOTE_TARGET" --min-age "${RETENTION_DAYS}d" --max-depth 1 \
    --include 'finance-*.zip' --include 'finance-*.db.gz'
else
  echo "Aviso: RETENTION_DAYS invalido; limpeza remota ignorada" >&2
fi

echo "Backup financeiro confirmado no destino remoto: $REMOTE_FILE"
