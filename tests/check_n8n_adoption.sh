#!/usr/bin/env bash
# Vérification sur un projet Compose jetable déjà démarré par la CI.
set -euo pipefail

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/legacy.yml" <<'YAML'
services:
  n8n:
    networks: [automation, data]
    environment:
      DB_TYPE: postgresdb
      DB_POSTGRESDB_HOST: postgres
      DB_POSTGRESDB_DATABASE: n8n_legacy_test
      DB_POSTGRESDB_USER: ${POSTGRES_USER}
      DB_POSTGRESDB_PASSWORD: ${POSTGRES_PASSWORD}
YAML
cat > "$tmp/workflow.json" <<'JSON'
{
  "name": "LP1-04 migration fixture",
  "active": false,
  "nodes": [],
  "connections": {},
  "settings": {}
}
JSON
chmod 644 "$tmp/workflow.json"

docker compose exec -T postgres sh -ec 'createdb -U "$POSTGRES_USER" n8n_legacy_test'
legacy=(docker compose -f docker-compose.yml -f "$tmp/legacy.yml" run --rm --no-deps -T)
"${legacy[@]}" -v "$tmp/workflow.json:/tmp/workflow.json:ro" n8n \
  import:workflow --input=/tmp/workflow.json
"${legacy[@]}" --entrypoint /bin/sh n8n -ec '
  umask 077
  node -e "process.stdout.write(require(\"node:crypto\").randomBytes(32).toString(\"hex\"))" \
    > /home/node/.n8n/adoption-test.key
  exec n8n export:entities --outputDir=/home/node/.n8n/adoption-test \
    --keyFile=/home/node/.n8n/adoption-test.key --includeExecutionHistoryDataTables=true
'

sqlite=(docker compose run --rm --no-deps -T n8n)
docker compose run --rm --no-deps -T --entrypoint /bin/sh n8n -ec '
  test ! -e /home/node/.n8n/database.sqlite
  exec n8n import:entities --inputDir=/home/node/.n8n/adoption-test \
    --keyFile=/home/node/.n8n/adoption-test.key --truncateTables
'
"${sqlite[@]}" export:workflow --all --output=/home/node/.n8n/adoption-test/workflows.json
docker compose run --rm --no-deps -T --entrypoint node n8n -e '
  const assert = require("node:assert/strict");
  const workflows = require("/home/node/.n8n/adoption-test/workflows.json");
  assert.equal(workflows.length, 1);
  assert.equal(workflows[0].name, "LP1-04 migration fixture");
  assert.equal(workflows[0].active, false);
  console.log("Workflow fictif préservé de PostgreSQL vers SQLite");
'
