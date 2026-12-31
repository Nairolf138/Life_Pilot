#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 1 ]]; then
  echo "Usage: bash tests/check_local_backup.sh BUILT_API_IMAGE" >&2
  exit 1
fi

fixture_dir=$(mktemp -d)
source_project="lifepilot-backup-source-$$"
target_project="lifepilot-backup-target-$$"
export COMPOSE_FILE="$PWD/docker-compose.yml:$fixture_dir/local.yml"
export GNUPGHOME="$fixture_dir/gnupg"
mkdir "$GNUPGHOME"
chmod 700 "$GNUPGHOME"
export BACKUP_ENCRYPTION_PASSPHRASE="$(openssl rand -hex 32)"

cleanup() {
  docker compose -p "$source_project" down --volumes >&2 || true
  docker compose -p "$target_project" down --volumes >&2 || true
  rm -rf -- "$fixture_dir"
}
trap cleanup EXIT

cat > "$fixture_dir/local.yml" <<YAML
services:
  api:
    image: $1
    pull_policy: never
    environment:
      STORAGE_BACKEND: local
YAML
printf 'STORAGE_BACKEND=local\n' > "$fixture_dir/backup.env"

docker compose -p "$source_project" up --wait postgres
docker compose -p "$source_project" run --rm --no-deps -T api python -m app.db.migrate /srv/database
docker compose -p "$source_project" run --rm --no-deps -T api python - seed < tests/check_local_backup_data.py
COMPOSE_PROJECT_NAME="$source_project" scripts/backup.sh --encrypt --skip-n8n \
  --env-file "$fixture_dir/backup.env" --output-dir "$fixture_dir/published"

archives=("$fixture_dir/published/"*.tar.gz.gpg)
[[ ${#archives[@]} == 1 && -f "${archives[0]}.sha256" ]]
archive=${archives[0]}
test "$(find "$fixture_dir/published" -maxdepth 1 -type f | wc -l)" -eq 2

docker compose -p "$target_project" up --wait postgres
cp "$archive" "$fixture_dir/altered.gpg"
printf 'corrupt\n' >> "$fixture_dir/altered.gpg"
cp "$archive.sha256" "$fixture_dir/altered.gpg.sha256"
if COMPOSE_PROJECT_NAME="$target_project" scripts/restore.sh "$fixture_dir/altered.gpg" \
    --decrypt --yes --env-file "$fixture_dir/backup.env" > "$fixture_dir/refus.log" 2>&1; then
  echo "L’archive altérée aurait dû être refusée" >&2
  exit 1
fi
grep -q 'Backup archive checksum mismatch' "$fixture_dir/refus.log"

docker compose -p "$target_project" exec -T postgres sh -ec '
  psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE TABLE restore_guard_fixture (id integer)"'
if COMPOSE_PROJECT_NAME="$target_project" scripts/restore.sh "$archive" \
    --decrypt --yes --env-file "$fixture_dir/backup.env" > "$fixture_dir/refus.log" 2>&1; then
  echo "La base déjà initialisée aurait dû être refusée" >&2
  exit 1
fi
grep -q 'PostgreSQL database for a local restore must be empty' "$fixture_dir/refus.log"
docker compose -p "$target_project" exec -T postgres sh -ec '
  psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP TABLE restore_guard_fixture"'

COMPOSE_PROJECT_NAME="$target_project" scripts/restore.sh "$archive" \
  --decrypt --yes --env-file "$fixture_dir/backup.env"
docker compose -p "$target_project" run --rm --no-deps -T api python -m app.db.migrate /srv/database
docker compose -p "$target_project" run --rm --no-deps -T api python - verify < tests/check_local_backup_data.py

if COMPOSE_PROJECT_NAME="$target_project" scripts/restore.sh "$archive" \
    --decrypt --yes --env-file "$fixture_dir/backup.env" > "$fixture_dir/refus.log" 2>&1; then
  echo "Le volume déjà rempli aurait dû être refusé" >&2
  exit 1
fi
grep -q 'target api_documents volume must be empty' "$fixture_dir/refus.log"
docker compose -p "$source_project" run --rm --no-deps -T api python - verify < tests/check_local_backup_data.py
