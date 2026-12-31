# Développement local de LifePilot

Le projet Compose de développement utilise PostgreSQL 16, FastAPI et Next.js. Les documents de test sont stockés dans le volume privé `api_documents`. Les profils `redis`, `minio` et `n8n` permettent de démarrer ces services à la demande. Le socle local utilise des données fictives et des ports de bouclage.

## Démarrer depuis un clone vierge

Installez Docker Engine 28 ou ultérieur avec BuildKit, Compose 2.24 ou ultérieur et OpenSSL. Docker 28 corrige l’accès aux ports de bouclage depuis les hôtes voisins. Depuis la racine du dépôt, créez le fichier local pour un nouveau projet de test. [Publication de ports Docker](https://docs.docker.com/engine/network/port-publishing/)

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

La commande API doit retourner `{"status":"ok","service":"api"}`, la page de connexion doit répondre HTTP 200 et le journal PostgreSQL doit contenir treize entrées pour cette version. Le démarrage de l’API attend la réussite des migrations. Les vérifications HTTP couvrent la disponibilité des processus.

Compose transmet `JWT_SECRET` à l’API comme `SECRET_KEY`. Si vous lancez l’API directement, configurez `SECRET_KEY` avec une clé d’au moins 32 octets et utilisez `--no-proxy-headers` avec Uvicorn pour reproduire le comportement de la limite de débit sous Compose. L’API vérifie la clé au démarrage. Pour remplacer la clé dans `.env` sur un projet en cours d’exécution, recréez le service avec `docker compose -p lifepilot-dev up --no-deps --force-recreate --wait api`. Le changement invalide les jetons d’accès et de rafraîchissement existants. [Gestion des secrets](security.md#gestion-des-secrets) et [authentification](security.md#authentification)

Gardez le mot de passe PostgreSQL au format hexadécimal pour son interpolation dans l’URL. Si un port est pris, changez `WEB_PORT` ou `API_PORT` et l’URL `NEXT_PUBLIC_*` correspondante, puis reconstruisez le Web. Les variables publiques sont intégrées au build et l’origine Web configure CORS. L’URL interne `http://api:8000` sert aux requêtes depuis le serveur Next.js.

`docker compose -p lifepilot-dev down` arrête le projet et conserve ses volumes. Pour produire une copie chiffrée de PostgreSQL et du volume documentaire, suivez la [procédure de sauvegarde et de restauration](#sauvegarder-et-restaurer-le-stockage-local).

## Réseau et accès privé

Compose publie uniquement le Web et l’API sur `127.0.0.1`. Le navigateur appelle l’API via `NEXT_PUBLIC_API_URL` et Next.js l’atteint aussi par le réseau `frontend`. Les autres réseaux Compose sont internes.

| Réseau | Services |
| --- | --- |
| `frontend` | Web, API |
| `data` | API, PostgreSQL, MinIO dans son profil |
| `automation` | API, n8n dans son profil |
| `cache` | Redis dans son profil, réservé à un futur consommateur |

### Accès distant depuis le VPN

Sur l’hôte cible, autorisez le port SSH depuis le VPN et créez un compte de tunnel dédié avec une clé publique. Adaptez les deux destinations de la [configuration OpenSSH de référence](examples/lifepilot-tunnel.sshd.conf) aux ports de bouclage de Compose. Le compte autorise les redirections locales vers Web et API et refuse les sessions shell, les redirections inverses et les sockets Unix.

Contrôlez la syntaxe et la politique effective avant de recharger OpenSSH. Dans l’exemple, remplacez l’adresse par celle du poste client sur le VPN.

```sh
sudo sshd -t
sudo sshd -T -C user=lifepilot-tunnel,host=poste-vpn,addr=100.64.0.10 |
  awk '$1 ~ /^(authenticationmethods|allowtcpforwarding|allowstreamlocalforwarding|permitopen|maxsessions)$/'
```

Conservez un accès d’administration séparé pendant le rechargement. Depuis le poste client sur le VPN, vérifiez l’empreinte de la clé hôte, enregistrez la clé vérifiée dans `known_hosts` puis transférez les deux ports. Les ports locaux de l’exemple correspondent aux URL de développement intégrées au build Web.

```sh
ssh -NT -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes \
  -L 127.0.0.1:3000:127.0.0.1:3000 \
  -L 127.0.0.1:8000:127.0.0.1:8000 \
  lifepilot-tunnel@hote-vpn
```

Vérifiez `http://localhost:3000/login` et `http://localhost:8000/health` à travers ce tunnel. Pour contrôler le cloisonnement, vérifiez que le port SSH répond depuis le VPN, que la politique d’entrée écarte les interfaces publiques et qu’une redirection vers un autre port est refusée par OpenSSH. PostgreSQL, Redis, MinIO et n8n s’administrent avec `docker compose exec` sur l’hôte via le compte d’administration. L’accès depuis Internet et les comptes réels restent soumis à G1.

La CI utilise `tests/check_private_ssh.sh` pour ouvrir un vrai tunnel sur un démon jetable avec des clés temporaires. Elle teste les deux routes et les refus d’une troisième destination TCP, d’une redirection inverse et d’un shell. La vérification du trajet VPN sur l’hôte cible demeure une étape distincte.

### Profils facultatifs

- **Redis.** Choisissez un mot de passe de développement dans `REDIS_PASSWORD`, puis démarrez le profil `redis`. Son contrôle de santé vérifie `PONG` avec authentification.
- **MinIO.** Fournissez `MINIO_IMAGE_REPOSITORY` et les 64 caractères de `MINIO_IMAGE_DIGEST` d’une image MinIO compatible, vérifiée et disponible dans un registre de confiance. La valeur de repli sert au rendu Compose et ne correspond à aucune image publiée. Renseignez `MINIO_ROOT_PASSWORD` avant d’activer le profil. Créez un bucket privé et un identifiant S3 limité à ce bucket pour l’API. Configurez `STORAGE_BACKEND=s3`, `STORAGE_S3_ENDPOINT_URL=http://minio:9000`, `STORAGE_S3_USE_SSL=false` et les paramètres du bucket dans `STORAGE_S3_*` pour le réseau interne de développement. Le profil accepte un client d’administration compatible via `MINIO_CLIENT`, dont la valeur habituelle est `mc`. [Image S3 optionnelle](#essayer-le-profil-s3-avec-silo)
- **n8n.** Le profil utilise SQLite dans `n8n_data`. n8n charge ses paramètres propres depuis `.env.n8n` si ce fichier privé existe. Conservez la clé de chiffrement d’origine lors d’un transfert d’identifiants. Le secret du webhook LifePilot reste distinct du JWT et de la clé n8n. [Workflows et variables](workflows-n8n.md#variables-et-principes-communs)

### Essayer le profil S3 avec Silo

PGSTY Silo est un fork communautaire de MinIO. Le registre de l’image MinIO d’origine exige une autorisation. La CI utilise une image Silo publiée et épinglée. Le stockage de documents local reste le choix par défaut. [Publication Silo et digest](https://github.com/pgsty/silo/releases/tag/RELEASE.2026-11-12T00-00-00Z)

Pour un projet de développement neuf, ajoutez ces paramètres à votre `.env` privé. Renseignez également un mot de passe de développement dans `MINIO_ROOT_PASSWORD`.

```dotenv
MINIO_IMAGE_REPOSITORY=docker.io/pgsty/silo
MINIO_IMAGE_DIGEST=c20d112390b9a9ce8c11b8af95ad35bcaa62f4759663c09c936cd8d2b511f329
MINIO_CLIENT=mcli
```

Démarrez le profil avec `docker compose -p lifepilot-s3-dev --profile minio up --build --wait`. Configurez le bucket privé et l’identifiant S3 de l’API dans ce projet. Utilisez le même nom pour `MINIO_BUCKET` dans les scripts de sauvegarde et `STORAGE_S3_BUCKET` dans l’API. Les scripts utilisent le client configuré dans le conteneur.

Pour des volumes existants, gardez la configuration et le volume d’origine. Testez le transfert des objets sur une copie isolée et vérifiez les clés et empreintes des fichiers avant un changement de fournisseur. Un retour arrière consiste à redémarrer l’ancienne configuration avec son volume d’origine. La compatibilité de migration des volumes historiques reste à vérifier dans ce dépôt. [Guide éditeur de migration](https://silo.pgsty.com/compatibility/migration/)

### Reprendre un n8n auparavant stocké dans PostgreSQL

Sur une copie isolée disposant du dump et du volume `n8n_data` d’origine, arrêtez n8n pendant le transfert. Conservez la même version d’image et la même clé de chiffrement. Depuis le checkout avec l’ancienne configuration et PostgreSQL en marche, exportez les entités vers le volume de la copie.

```sh
docker compose -p lifepilot-n8n-adoption --profile n8n run --rm --no-deps -T \
  --entrypoint /bin/sh n8n -ec '
    set -C
    umask 077
    node -e "process.stdout.write(require(\"node:crypto\").randomBytes(32).toString(\"hex\"))" \
      > /home/node/.n8n/adoption.key
    exec n8n export:entities --outputDir=/home/node/.n8n/adoption-export \
      --keyFile=/home/node/.n8n/adoption.key --includeExecutionHistoryDataTables=true
  '
```

Depuis le checkout mis à jour, avec le même projet isolé et le volume de la copie, importez l’archive dans un fichier SQLite neuf. Si SQLite existe déjà, repartez d’une copie propre du volume d’origine. La commande refuse un fichier SQLite existant.

```sh
docker compose -p lifepilot-n8n-adoption --profile n8n run --rm --no-deps -T \
  --entrypoint /bin/sh n8n -ec '
    test ! -e /home/node/.n8n/database.sqlite
    exec n8n import:entities --inputDir=/home/node/.n8n/adoption-export \
      --keyFile=/home/node/.n8n/adoption.key --truncateTables
  '
docker compose -p lifepilot-n8n-adoption --profile n8n run --rm --no-deps -T n8n \
  unpublish:workflow --all
```

Vérifiez les workflows importés et leurs identifiants avant activation. L’archive d’adoption contient des données privées chiffrées. Conservez sa clé sous accès restreint et séparément de l’archive après le transfert. Pour revenir en arrière, redémarrez l’ancienne configuration avec sa base PostgreSQL et son volume d’origine.

## Sauvegarder et restaurer le stockage local

Cette procédure couvre PostgreSQL et le volume `api_documents` du profil par défaut (`STORAGE_BACKEND=local`). Installez GnuPG et fournissez `BACKUP_ENCRYPTION_PASSPHRASE` depuis un coffre de secrets. Choisissez un répertoire privé hors du dépôt pour la sortie. Les scripts manipulent également le dump et les fichiers en clair dans un répertoire temporaire privé. Sur un hôte avec des données réelles, définissez `TMPDIR` sur un espace privé et chiffré.

Suspendez les écritures de l’API, de n8n et des autres clients pendant la copie de PostgreSQL et des documents, puis reprenez-les après le succès de la commande. PostgreSQL doit rester démarré et l’image API du projet doit être disponible. Pour le socle seul, utilisez les commandes suivantes.

```sh
docker compose -p lifepilot-dev stop api
COMPOSE_PROJECT_NAME=lifepilot-dev scripts/backup.sh --encrypt --skip-n8n \
  --output-dir /chemin/prive/sauvegardes
docker compose -p lifepilot-dev start api
```

Copiez le fichier `.tar.gz.gpg` et son fichier `.sha256` dans le même répertoire privé hors machine. Conservez la phrase secrète séparément. Vérifiez le transfert avec `sha256sum -c` depuis le répertoire des deux fichiers.

Pour tester la restauration, utilisez un nouveau projet Compose et la version de LifePilot qui a produit la sauvegarde. Démarrez uniquement PostgreSQL. L’API utilisera le volume du nouveau projet et les clients du projet d’origine peuvent rester arrêtés pendant la vérification.

```sh
docker compose -p lifepilot-restauration build api
docker compose -p lifepilot-restauration up --wait postgres
COMPOSE_PROJECT_NAME=lifepilot-restauration scripts/restore.sh \
  /chemin/prive/sauvegardes/lifepilot-backup-HORODATAGE.tar.gz.gpg --decrypt
docker compose -p lifepilot-restauration run --rm --no-deps -T api \
  python -m app.db.migrate /srv/database
```

Le script vérifie le fichier `.sha256` lorsqu’il accompagne l’archive. La restauration locale exige une base sans tables publiques et un volume documentaire vide. Les droits PostgreSQL sont exclus du dump. Réappliquez les droits si vous utilisez [le mode restreint](#séparer-les-droits-postgresql-de-lapi-et-des-migrations). Vérifiez ensuite des valeurs financières et leur provenance, ainsi que l’accès du propriétaire aux documents et leurs empreintes. L’API et le Web peuvent être démarrés sur des ports de bouclage distincts pour cette vérification.

Avant une mise à jour, testez la sauvegarde sur la version qui l’a produite, puis vérifiez les migrations et le parcours métier sur la copie mise à jour. Pour revenir à la version précédente, repartez de cette sauvegarde avec cette version dans un projet distinct. En cas d’interruption entre l’import PostgreSQL et la copie des fichiers, relancez la restauration dans un nouveau projet vierge. Conservez le projet et la sauvegarde d’origine jusqu’à la fin des vérifications. Les exports n8n suivent une procédure distincte.

## Migrations et retour arrière

L’API applique `001_initial_schema.sql`, le catalogue de catégories, puis les migrations restantes dans l’ordre lexicographique de leurs noms complets. Les deux fichiers `002_*` ont chacun une entrée distincte et conservent leur nom historique. Le catalogue précède les mises à jour de catégories de `002_document_requirements.sql`.

PostgreSQL verrouille l’exécution des migrations concurrentes. Le journal enregistre l’ordre et le SHA-256 de chaque fichier. Tout échec annule le lot en cours avec ses entrées de journal. Ajoutez les nouveaux scripts à la fin de l’ordre existant et conservez les fichiers déjà appliqués.

Pour une base avec journal, la procédure reprend les migrations à la suite des entrées vérifiées. Pour revenir à un schéma antérieur après une migration réussie, restaurez une sauvegarde correspondante dans un environnement isolé. Le journal détecte un jeu de scripts plus ancien et bloque le démarrage.

La migration `007_assistant_action_previews.sql` ajoute une table dédiée aux confirmations temporaires de l’assistant. Elle s’applique au démarrage et préserve les rappels existants. Après la mise à jour, les actions en attente d’une confirmation doivent être prévisualisées à nouveau.

La migration `008_audit_login.sql` ajoute le résultat et l’identifiant de corrélation au journal d’audit existant et autorise les événements de connexion. Elle conserve les événements déjà enregistrés.

La migration `009_auth_rate_limits.sql` ajoute une table de compteurs temporaires pour les routes de connexion et de rafraîchissement.

La migration `010_audit_document_download.sql` autorise les événements de téléchargement documentaire dans le journal d’audit et exige leur résultat. Elle conserve les événements enregistrés auparavant.

La migration `011_audit_document_reads.sql` étend le journal aux consultations de métadonnées et aux lectures de fichiers pour l’extraction. Le résultat est obligatoire pour ces deux événements.

### Adopter une base historique sans journal

Cette procédure couvre le schéma historique complet jusqu’à `006_create_tax_year_file_documents.sql` avec le catalogue système initial. Utilisez un nouveau projet Compose et un dump PostgreSQL au format personnalisé dans un répertoire privé hors du dépôt. Gardez le volume d’origine et la sauvegarde. Arrêtez les écritures sur la copie pendant toute l’opération.

Préparez PostgreSQL et l’image API dans le projet isolé. Pour générer la base de référence, utilisez les huit scripts de la version `e7f2b61`, du schéma initial à la migration 006 en incluant le catalogue. Si le dépôt contient depuis des migrations supplémentaires, construisez l’image de référence à partir de ce commit.

```sh
docker compose -p lifepilot-adoption up --wait postgres
docker compose -p lifepilot-adoption build api
docker compose -p lifepilot-adoption exec -T postgres sh -eu -c '
  pg_restore --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --single-transaction
  createdb --username "$POSTGRES_USER" lifepilot_reference
' < /chemin/prive/postgres.dump
docker compose -p lifepilot-adoption run --rm --no-deps api sh -eu -c '
  export DATABASE_URL="${DATABASE_URL%/*}/lifepilot_reference"
  exec python -m app.db.migrate /srv/database
'
docker compose -p lifepilot-adoption exec -T postgres sh -eu -c '
  export PGUSER="$POSTGRES_USER"
  exec sh -s -- "$POSTGRES_DB" lifepilot_reference
' < scripts/adopt_legacy_migrations.sh
```

Le script vérifie l’empreinte des huit entrées de référence et compare les dumps de schéma. Les propriétaires et les droits sont exclus de la comparaison. Il compare aussi les noms et types des catégories système globales. La seule écriture sur la copie est la création du journal et de ses entrées dans une transaction. Les identifiants, montants, devises, données sources et réglages documentaires restent ceux de la copie restaurée. L’horodatage du journal correspond à l’adoption.

Si le schéma est partiel, contient des objets supplémentaires ou si le catalogue système diverge, le script échoue et laisse la copie utilisable pour diagnostic. Examinez l’écart sur la copie avant toute nouvelle tentative. Pour annuler l’adoption, repartez de la sauvegarde d’origine dans un nouveau projet isolé.

Après adoption, revenez au checkout actuel et exécutez `docker compose -p lifepilot-adoption up --build --wait api` dans le même projet isolé. Contrôlez `/health`, les treize entrées de migration et le résultat des lectures métier utilisées pour vérifier la sauvegarde. La preuve disponible porte sur une base historique synthétique. La revue des droits et la restauration complète des documents relèvent de G1.

## Séparer les droits PostgreSQL de l’API et des migrations

Utilisez `docker-compose.restricted.yml` sur une base dédiée à LifePilot pour démarrer l’API avec le rôle `lifepilot_api`. Le compte configuré par `POSTGRES_USER` possède le schéma et applique les migrations. Placez une valeur distincte produite par `openssl rand -hex 32` dans `POSTGRES_API_PASSWORD` du fichier `.env` privé. [Droits sur le journal](security.md#audit-trail)

Depuis un clone vierge, après avoir préparé le fichier `.env`, démarrez PostgreSQL et construisez l’image API dans le projet choisi. Sur un projet existant, utilisez son nom et arrêtez l’API avant de préparer la base.

```sh
docker compose -p lifepilot-dev up --wait postgres
docker compose -p lifepilot-dev build api
docker compose -p lifepilot-dev run --rm --no-deps api python -m app.db.migrate /srv/database
docker compose -p lifepilot-dev exec -T postgres sh -ec '
  psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"
' < database/permissions/api_runtime.sql
```

À la création du rôle ou lors d’une rotation, entrez deux fois la valeur de `POSTGRES_API_PASSWORD` à l’invite de `psql`.

```sh
docker compose -p lifepilot-dev exec postgres sh -ec '
  psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\password lifepilot_api"
'
docker compose -p lifepilot-dev -f docker-compose.yml -f docker-compose.restricted.yml up --build --wait
```

Lors d’une mise à jour ou après restauration d’une sauvegarde, appliquez les migrations puis le script de droits avant de redémarrer l’API en mode restreint. Le dump PostgreSQL exclut les droits. Pour revenir au démarrage de développement, relancez le projet avec le fichier Compose de base. Le compte configuré par `POSTGRES_USER` reprend alors les connexions de l’API.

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
  TEST_POSTGRES_CONTAINER="$(docker compose -p lifepilot-tests -f docker-compose.test.yml ps -q postgres-test)" \
  PYTHONPATH=apps/api apps/api/.venv/bin/python -m pytest -q \
  -o asyncio_default_fixture_loop_scope=function apps/api/tests tests
docker compose -p lifepilot-tests -f docker-compose.test.yml down -v
```

Le projet `lifepilot-tests` utilise une instance dédiée avec des identifiants fictifs. Chaque test d’intégration crée et supprime sa propre base. Le scénario métier vérifie le rejeu de l’import CSV, la transaction, la facture et la synthèse mensuelle. La suite vérifie aussi la confidentialité du texte extrait. Les tests d’adoption utilisent les clients PostgreSQL du conteneur indiqué par `TEST_POSTGRES_CONTAINER`, ou ceux de l’hôte si la variable est absente. Utilisez les clients de l’image PostgreSQL 16 du dépôt pour reproduire le test.

## Intégration continue

Le workflow [CI](../.github/workflows/ci.yml) déclenche les contrôles sur les pull requests et sur `main`. Il vérifie les lockfiles, audite les dépendances, exécute ESLint, TypeScript et le build Next.js, puis exécute Ruff et la suite Python sur l’instance PostgreSQL de test. Ruff contrôle les erreurs Python, les imports inutilisés, les règles Bugbear et les règles de compatibilité Python. Les tests de migration et le parcours CSV utilisent leurs propres bases jetables.

Pour rejouer les contrôles de lint et d’audit localement avec les dépendances installées :

```sh
corepack pnpm audit
corepack pnpm --filter web lint
uv audit --project apps/api --locked
uv run --project apps/api --no-sync ruff check \
  --config apps/api/pyproject.toml --select E4,E7,E9,F,B,UP apps/api tests
```

La CI utilise exclusivement les fixtures synthétiques du dépôt. Le job Réseau Compose construit les images du dépôt, vérifie les réseaux des services et traite le transfert d’un workflow fictif de PostgreSQL vers SQLite. La vérification de l’accès VPN sur l’hôte cible et la restauration complète relèvent de G1.
