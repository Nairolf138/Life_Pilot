#!/bin/sh
# À exécuter sur une copie restaurée et isolée, pendant l'arrêt des écritures.
set -eu

fail() {
  printf '%s\n' "$1" >&2
  exit 1
}

[ "$#" -eq 2 ] || fail "Usage : adopt_legacy_migrations.sh BASE_RESTAURÉE BASE_DE_RÉFÉRENCE"
target_db=$1
reference_db=$2
for db in "$target_db" "$reference_db"; do
  case "$db" in
    ""|*[!a-zA-Z0-9_]*) fail "Nom de base invalide" ;;
  esac
done
[ "$target_db" != "$reference_db" ] || fail "Deux bases distinctes sont requises"

workdir=$(mktemp -d /tmp/lifepilot-adoption.XXXXXX)
trap 'rm -rf "$workdir"' EXIT

query() {
  psql -X -w -v ON_ERROR_STOP=1 "$@"
}

has_journal=$(query -d "$target_db" -At -c "SELECT to_regclass('public.lifepilot_migrations') IS NOT NULL")
if [ "$has_journal" = t ]; then
  fail "La copie possède déjà un journal de migrations"
fi

query -d "$reference_db" -c 'COPY (
  SELECT sequence, script, sha256 FROM public.lifepilot_migrations ORDER BY sequence
) TO STDOUT' > "$workdir/journal"
# SHA-256 du journal TSV de e7f2b61, de 001_initial_schema.sql à 006 inclus.
baseline_sha256=3ae9295e2703d87cc266e843b0042c638a42e4b141f4eaa5a89fa9049962cdb6
journal_hash=$(sha256sum < "$workdir/journal")
[ "${journal_hash%% *}" = "$baseline_sha256" ] || fail "Journal de référence incompatible"

dump_schema() {
  # La clé constante rend la comparaison déterministe. Ces dumps ne sont pas exécutés.
  pg_dump -w --schema-only --no-owner --no-acl --restrict-key=LifePilotComparison \
    --exclude-table=public.lifepilot_migrations --dbname="$1"
}

dump_schema "$reference_db" > "$workdir/reference.sql"
dump_schema "$target_db" > "$workdir/target.sql"
cmp -s "$workdir/reference.sql" "$workdir/target.sql" || fail "Schéma historique divergent"

catalogue='COPY (
  SELECT name, type FROM public.categories
  WHERE user_id IS NULL AND parent_id IS NULL AND is_system
  ORDER BY name COLLATE "C", type COLLATE "C"
) TO STDOUT'
query -d "$reference_db" -c "$catalogue" > "$workdir/reference.tsv"
query -d "$target_db" -c "$catalogue" > "$workdir/target.tsv"
cmp -s "$workdir/reference.tsv" "$workdir/target.tsv" || fail "Catalogue système divergent"

pg_dump -w --schema-only --no-owner --no-acl --table=public.lifepilot_migrations \
  --dbname="$reference_db" > "$workdir/journal.sql"
query -d "$target_db" --single-transaction \
  -c 'SELECT pg_advisory_xact_lock(1953202401)' \
  -f "$workdir/journal.sql" \
  -c "\\copy public.lifepilot_migrations (sequence, script, sha256) FROM '$workdir/journal'" \
  > /dev/null
printf '%s\n' "Journal adopté sur la copie restaurée"
