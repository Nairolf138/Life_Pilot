# Développement local de LifePilot

Le projet Compose de développement utilise PostgreSQL 16, FastAPI et Next.js. Les documents de test sont stockés dans le volume privé `api_documents`. Les profils `redis`, `minio` et `n8n` permettent de démarrer ces services à la demande. Le socle local utilise des données fictives et des ports de bouclage.

## Démarrer depuis un clone vierge

Installez Docker Engine avec BuildKit, le plugin Compose avec `--wait` et OpenSSL. Depuis la racine du dépôt, créez le fichier local pour un nouveau projet de test.

```sh
umask 077
cp -n .env.example .env
sed -i "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
sed -i "s/^JWT_SECRET=$/JWT_SECRET=$(openssl rand -hex 32)/" .env
docker compose -p lifepilot-dev config -q
docker compose -p lifepilot-dev up --build --wait
docker compose -p lifepilot-dev ps
curl -fsS http://localhost:8000/health
curl -fsS -o /dev/null http://localhost:3000/login
docker compose -p lifepilot-dev exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT count(*) FROM lifepilot_migrations"'
```

La commande API doit retourner `{"status":"ok","service":"api"}`, la page de connexion doit répondre HTTP 200 et le journal PostgreSQL doit contenir huit entrées pour cette version. Le démarrage de l’API attend la réussite des migrations. Les vérifications HTTP couvrent la disponibilité des processus.

Gardez le mot de passe PostgreSQL au format hexadécimal pour son interpolation dans l’URL. Si un port est pris, changez `WEB_PORT` ou `API_PORT` et l’URL `NEXT_PUBLIC_*` correspondante, puis reconstruisez le Web. Les variables publiques sont intégrées au build et l’origine Web configure CORS. L’URL interne `http://api:8000` sert aux requêtes depuis le serveur Next.js.

`docker compose -p lifepilot-dev down` arrête le projet et conserve ses volumes. Les scripts actuels de sauvegarde visent MinIO et n8n. La sauvegarde et la restauration du volume de documents local relèvent de LP1-06.

## Migrations et retour arrière

L’API applique `001_initial_schema.sql`, le catalogue de catégories, puis les migrations restantes dans l’ordre lexicographique de leurs noms complets. Les deux fichiers `002_*` ont chacun une entrée distincte et conservent leur nom historique. Le catalogue précède les mises à jour de catégories de `002_document_requirements.sql`.

PostgreSQL verrouille l’exécution des migrations concurrentes. Le journal enregistre l’ordre et le SHA-256 de chaque fichier. Tout échec annule le lot en cours avec ses entrées de journal. Ajoutez les nouveaux scripts à la fin de l’ordre existant et conservez les fichiers déjà appliqués.

Pour une base avec journal, la procédure reprend les migrations à la suite des entrées vérifiées. Pour une base créée avant ce journal, le démarrage échoue en laissant les données en place. Conservez le volume d’origine et travaillez à partir d’une sauvegarde restaurée dans un projet isolé. L’adoption exige de rapprocher le schéma et les effets des scripts déjà appliqués, notamment les catégories. Cette procédure d’adoption reste à valider avant de mettre à jour une base historique. Pour revenir à un schéma antérieur après une migration réussie, utilisez une sauvegarde correspondante dans un environnement isolé. Le journal détecte un jeu de scripts plus ancien et bloque le démarrage.

## Dépendances et tests

| Composant | Noyau | Installation verrouillée |
| --- | --- | --- |
| API | Python 3.12.14, FastAPI, SQLAlchemy et asyncpg, Pydantic, boto3, pypdf, passlib et bcrypt | `uv 0.13.9`, `apps/api/uv.lock` |
| Web | Node 22, Next.js 15, React 19 et TypeScript | `pnpm 9.15.0`, `pnpm-lock.yaml` |
| Données et orchestration | PostgreSQL 16, Redis 7, MinIO et n8n | Images et profils dans Compose |

```sh
uv sync --project apps/api --locked --extra dev --no-install-project
corepack pnpm install --frozen-lockfile
corepack pnpm --filter web build
corepack pnpm --filter web typecheck
docker compose -p lifepilot-tests -f docker-compose.test.yml up --wait
TEST_DATABASE_URL=postgresql+asyncpg://lifepilot:lifepilot@127.0.0.1:55432/lifepilot_test \
  PYTHONPATH=apps/api apps/api/.venv/bin/python -m pytest -q \
  -o asyncio_default_fixture_loop_scope=function apps/api/tests tests
docker compose -p lifepilot-tests -f docker-compose.test.yml down -v
```

Le projet `lifepilot-tests` utilise une instance dédiée avec des identifiants fictifs. Chaque test d’intégration crée et supprime sa propre base. Le scénario métier vérifie le rejeu de l’import CSV, la transaction, la facture et la synthèse mensuelle. La suite vérifie aussi la confidentialité du texte extrait.

Les tests du socle couvrent PostgreSQL et le stockage local. Les profils optionnels, la revue du réseau, la restauration et la CI font partie des travaux restants de la phase 1.
