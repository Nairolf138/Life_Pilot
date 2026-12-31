#!/usr/bin/env bash
set -euo pipefail
umask 077

usage() {
  cat <<'USAGE'
Usage: scripts/restore.sh BACKUP_ARCHIVE [--decrypt] [--env-file FILE] [--yes]

Restores a Life Pilot backup created by scripts/backup.sh:
  - PostgreSQL custom dump into the docker compose postgres service
  - documents into a fresh local api_documents volume or the configured MinIO/S3 storage
  - minimal post-restore checks for PostgreSQL and document backup contents

Options:
  --decrypt        Decrypt BACKUP_ARCHIVE with gpg first. BACKUP_ENCRYPTION_PASSPHRASE must be set.
  --env-file FILE  Environment file to load (default: ./.env when present).
  --yes            Do not prompt for destructive restore confirmation.
  -h, --help       Show this help.
USAGE
}

[[ $# -gt 0 ]] || { usage >&2; exit 1; }
ARCHIVE=""
ENV_FILE="${BACKUP_ENV_FILE:-.env}"
DECRYPT=false
ASSUME_YES=false
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE=(docker compose)
source "$PROJECT_DIR/scripts/backup_local_documents.sh"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --decrypt) DECRYPT=true; shift ;;
    --env-file) [[ $# -ge 2 ]] || { echo "--env-file requires a value" >&2; exit 1; }; ENV_FILE="$2"; shift 2 ;;
    --yes) ASSUME_YES=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) [[ -z "$ARCHIVE" ]] || { echo "Unexpected argument: $1" >&2; exit 1; }; ARCHIVE="$1"; shift ;;
  esac
done
[[ -n "$ARCHIVE" ]] || { echo "BACKUP_ARCHIVE is required" >&2; exit 1; }

cd "$PROJECT_DIR"
if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

require() { command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }; }
require docker
require tar
require sha256sum

if [[ -f "$ARCHIVE.sha256" ]]; then
  read -r expected_hash _ < "$ARCHIVE.sha256"
  actual_hash="$(sha256sum < "$ARCHIVE")"
  if [[ ! "$expected_hash" =~ ^[0-9a-f]{64}$ || "$expected_hash" != "${actual_hash%% *}" ]]; then
    echo "Backup archive checksum mismatch" >&2
    exit 1
  fi
fi

POSTGRES_DB="${POSTGRES_DB:-lifepilot}"
POSTGRES_USER="${POSTGRES_USER:-lifepilot}"
MINIO_BUCKET="${MINIO_BUCKET:-documents}"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

RESTORE_ARCHIVE="$ARCHIVE"
if [[ "$DECRYPT" == true ]]; then
  require gpg
  : "${BACKUP_ENCRYPTION_PASSPHRASE:?BACKUP_ENCRYPTION_PASSPHRASE is required with --decrypt}"
  RESTORE_ARCHIVE="$WORK_DIR/backup.tar.gz"
  gpg --batch --yes --pinentry-mode loopback --decrypt --passphrase-fd 3 \
    --output "$RESTORE_ARCHIVE" "$ARCHIVE" 3<<<"$BACKUP_ENCRYPTION_PASSPHRASE"
fi

if [[ "$ASSUME_YES" == false ]]; then
  read -r -p "This will overwrite database '$POSTGRES_DB' and documents. Type RESTORE to continue: " CONFIRM
  [[ "$CONFIRM" == "RESTORE" ]] || { echo "Restore cancelled."; exit 1; }
fi

tar -C "$WORK_DIR" -xzf "$RESTORE_ARCHIVE"
BACKUP_ROOT="$(find "$WORK_DIR" -mindepth 1 -maxdepth 1 -type d -name 'lifepilot-backup-*' -print -quit)"
[[ -n "$BACKUP_ROOT" && -f "$BACKUP_ROOT/postgres.dump" ]] || { echo "Invalid backup archive" >&2; exit 1; }

LOCAL_DOCUMENTS=false
if [[ -f "$BACKUP_ROOT/manifest.txt" ]] && grep -qx 'documents_source=local_volume' "$BACKUP_ROOT/manifest.txt"; then
  LOCAL_DOCUMENTS=true
  [[ -d "$BACKUP_ROOT/documents" ]] || { echo "Missing local documents in archive" >&2; exit 1; }
  local_document_volume check-empty
  database_empty="$("${COMPOSE[@]}" exec -T postgres psql -X -At -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --command "SELECT NOT EXISTS (SELECT FROM pg_tables WHERE schemaname = 'public')")"
  if [[ "$database_empty" != t ]]; then
    echo "The target PostgreSQL database for a local restore must be empty" >&2
    exit 1
  fi
fi

echo "[restore] Restoring PostgreSQL database '$POSTGRES_DB'..."
RESTORE_OPTIONS=(--single-transaction --no-owner --no-privileges)
if [[ "$LOCAL_DOCUMENTS" == false ]]; then
  "${COMPOSE[@]}" exec -T postgres dropdb --username "$POSTGRES_USER" --if-exists "$POSTGRES_DB"
  "${COMPOSE[@]}" exec -T postgres createdb --username "$POSTGRES_USER" "$POSTGRES_DB"
  RESTORE_OPTIONS+=(--clean --if-exists)
fi
"${COMPOSE[@]}" exec -T postgres pg_restore \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  "${RESTORE_OPTIONS[@]}" \
  < "$BACKUP_ROOT/postgres.dump"

echo "[restore] Restoring documents..."
if [[ "$LOCAL_DOCUMENTS" == true ]]; then
  tar -C "$BACKUP_ROOT/documents" -cf - . | local_document_volume restore
elif [[ -d "$BACKUP_ROOT/documents" ]]; then
  if "${COMPOSE[@]}" exec -T minio sh -lc 'command -v "${MINIO_CLIENT:-mc}" >/dev/null 2>&1'; then
    "${COMPOSE[@]}" exec -T minio rm -rf /tmp/lifepilot-documents-restore
    "${COMPOSE[@]}" cp "$BACKUP_ROOT/documents/." minio:/tmp/lifepilot-documents-restore/
    "${COMPOSE[@]}" exec -T minio sh -lc \
      'client=${MINIO_CLIENT:-mc}
       "$client" alias set local http://127.0.0.1:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null &&
       "$client" mb --ignore-existing "local/$1" &&
       "$client" mirror --overwrite /tmp/lifepilot-documents-restore "local/$1"' sh "$MINIO_BUCKET"
    "${COMPOSE[@]}" exec -T minio rm -rf /tmp/lifepilot-documents-restore
  else
    "${COMPOSE[@]}" exec -T minio sh -lc 'find /data -mindepth 1 -maxdepth 1 -exec rm -rf {} +'
    "${COMPOSE[@]}" cp "$BACKUP_ROOT/documents/." minio:/data/
  fi
fi

echo "[restore] Running minimal post-restore checks..."
"${COMPOSE[@]}" exec -T postgres pg_isready --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"
"${COMPOSE[@]}" exec -T postgres psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --tuples-only --command 'select count(*) from information_schema.tables;' >/dev/null
DOC_COUNT="$(find "$BACKUP_ROOT/documents" -type f | wc -l | tr -d ' ')"
[[ "$DOC_COUNT" =~ ^[0-9]+$ ]] || { echo "Unable to count restored documents" >&2; exit 1; }
echo "[restore] PostgreSQL is reachable and backup contained $DOC_COUNT document file(s)."
