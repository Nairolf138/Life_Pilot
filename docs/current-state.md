# État technique initial (3 décembre 2026)

Référence : audit statique du commit `fdab5422a7f087a43d9d663e7e3a16d270e0b1dd`. Ce document est un instantané, à mettre à jour avec les preuves de livraison ; aucun test n'a été exécuté dans le cadre de la réorientation.

| Observation | Preuve dans le dépôt | Action |
| --- | --- | --- |
| Connecteurs externes non implémentés | `apps/api/app/connectors/open_banking/gocardless.py`, `connectors/assets/binance_connector.py`, `etoro_connector.py` : méthodes levant NotImplementedError | LP2-01 à 04 |
| Synchronisation d'actifs locale | `apps/api/app/services/asset_service.py` : recalcul et last_price_sync_at mis à jour sans prix externe | LP2-05 |
| Patrimoine incomplet | `apps/api/app/services/net_worth_service.py` : somme soldes/actifs de devise préférée, sans traitement explicite des passifs ni conversion | LP3-01 à 03 |
| Assistant SQL/règles | `apps/api/app/services/assistant_service.py` : snapshots, catégories de réponse et création de rappel ; pas de LLM intégré observé | LP4-01 à 03 |
| Confirmation déterministe | même service : jeton dérivé du secret, utilisateur, payload, sans expiration effective/usage unique | LP1-05 |
| Déploiement non démontré | `docker-compose.yml` : build API/Web mais aucun Dockerfile correspondant dans l'arbre ; ports internes publiés, images latest | LP1-01, 04 |
| CI non visible | absence de `.github/workflows` dans l'arbre audité | LP1-03 |
| Migrations à examiner | deux fichiers préfixés 002 dans `database/migrations` | LP1-02 |
| Socle métier existant | services transactions, documents, contrats, OCR, rappels, fiscalité ; scénario `tests/integration/test_user_finance_document_flow.py` | LP1-07 |
| Tests de connecteurs limités | `tests/unit/test_asset_connectors.py` vérifie les méthodes publiques en lecture seule, pas de synchronisation distante | LP2-07 |

Ne pas inférer un incident de sécurité réel à partir d'une configuration de développement. Ne pas utiliser de données réelles tant que G1 n'est pas passée. Les coûts, droits et couverture de chaque fournisseur restent à confirmer avant implémentation.

## Phase 1, socle local

La tranche LP1-01 / LP1-02 ajoute les images API et Web, les dépendances verrouillées et l’application des migrations avant le démarrage de l’API. PostgreSQL reste interne au projet Compose et les ports Web/API sont liés à la boucle locale. Le profil de démarrage utilise le stockage de documents local. [Procédure et retour arrière](developpement-local.md)

| Vérification | Résultat dans l’environnement de développement |
| --- | --- |
| Dépendances et build Web | Installation verrouillée, build Next.js et contrôle TypeScript réussis |
| Compose | PostgreSQL, API et Web passent ensemble à l’état `healthy`. Le serveur Web atteint l’API sur le réseau interne |
| API et PostgreSQL | `/health` répond avec le statut attendu. Huit scripts sont inscrits au journal après initialisation et redémarrage |
| Web | `GET /login` répond HTTP 200 |
| Tests Python | 38 réussis, dont trois tests sur PostgreSQL 16. Le parcours synthétique couvre le rejeu de l’import, la provenance CSV, la facture et la synthèse mensuelle |
| Migrations PostgreSQL | Démarrage vierge, exécutions concurrentes, reprise sur base journalisée, annulation d’un script en échec et refus d’un historique absent ou divergent |

Dans le Cloud, les builds ont utilisé le certificat du proxy via un secret BuildKit temporaire. Le test simultané a utilisé des images recomposées à partir des systèmes de fichiers construits pour tenir dans le quota disque du moteur Docker. La commande complète `up --build --wait` avec les images d’origine est désormais couverte pour le socle par le job Réseau Compose. L’exécution des profils optionnels et la validation de G1 restent ouvertes.


## Phase 1, adoption des bases historiques

LP1-02 couvre une copie PostgreSQL 16 restaurée avec le schéma historique complet et le catalogue système initial. L’adoption compare la copie à une référence vierge construite avec les scripts historiques. Le démarrage standard continue d’exiger un journal compatible. [Procédure d’adoption](developpement-local.md#adopter-une-base-historique-sans-journal)

| Vérification sur PostgreSQL 16.16 | Résultat |
| --- | --- |
| Adoption après `pg_dump` et `pg_restore` | Le journal contient huit entrées et le migrateur les accepte. Les identifiants, montants, devises, données sources et préférences du scénario sont conservés |
| Démarrage après adoption | Dans un projet Compose isolé, PostgreSQL et l’API atteignent l’état `healthy`. `/health` répond avec le statut attendu et la base conserve le compte utilisateur synthétique |
| Cas de refus | Un index manquant, un catalogue incomplet, une empreinte de référence modifiée et un second lancement sont détectés. Les tests contrôlent la préservation des données |
| Régression | 42 tests réussis, dont sept sur PostgreSQL et le parcours CSV vers la synthèse mensuelle |

La procédure refuse les schémas divergents et les installations partielles. Les preuves concernent des données synthétiques. La CI, la restauration complète et les vérifications de sécurité et de réseau restent nécessaires pour G1.


## Phase 1, dépendances et intégration continue

L’audit de `main` au commit `b19eab1` a identifié six avis distincts dans les dépendances verrouillées. Les corrections sont ciblées sur deux chaînes de dépendances.

| Chaîne | Correction | Avis |
| --- | --- | --- |
| `python-jose` 3.5.0 → `ecdsa` 0.19.2 | PyJWT 2.15.1 remplace `python-jose`. La vérification conserve HS256 et exige une expiration. Les deux bibliothèques signalées sortent du lockfile | [GHSA-3qf3-8w2g-rqmx](https://github.com/advisories/GHSA-3qf3-8w2g-rqmx), [GHSA-wj6h-64fc-37mp](https://github.com/advisories/GHSA-wj6h-64fc-37mp) |
| Next.js 15.5.29 → PostCSS 8.4.31 | Une surcharge pnpm limitée à Next.js résout PostCSS en 8.5.34 | [GHSA-qx2v-qp2m-jg93](https://github.com/advisories/GHSA-qx2v-qp2m-jg93), [GHSA-6g55-p6wh-862q](https://github.com/advisories/GHSA-6g55-p6wh-862q), [GHSA-fxqj-rqcc-2cmp](https://github.com/advisories/GHSA-fxqj-rqcc-2cmp), [GHSA-r28c-9q8g-f849](https://github.com/advisories/GHSA-r28c-9q8g-f849) |

Après correction, `pnpm audit` ne signale aucun avis et les métadonnées PyPI par version ne signalent aucun avis actif pour les 49 versions verrouillées de l’API. L’API OSV utilisée par `uv audit` est inaccessible depuis le Cloud. L’accès aux détails Dependabot est refusé avec les droits du connecteur.

La suite locale compte 48 tests réussis, dont le parcours CSV jusqu’au tableau de bord sur PostgreSQL 16 et les contrôles des jetons d’accès et de rafraîchissement. Deux jetons fictifs émis avec l’ancienne bibliothèque ont été acceptés avec PyJWT. Le lint, le contrôle TypeScript et le build Web utilisent Node 22.23.5. [Commandes de vérification](developpement-local.md#intégration-continue)


GitHub Actions a validé les jobs Web et API/PostgreSQL sur la PR #63, y compris les audits des deux écosystèmes. [Exécution de référence](https://github.com/Nairolf138/Life_Pilot/actions/runs/47465869305)

Le catalogue public GitHub signale aussi `minimatch` 11.0.10 sur la chaîne du lint TypeScript de `main` au commit `fbaffe9`. Une surcharge pnpm limitée à `@typescript-eslint/typescript-estree` 8.74.0 fixe cette résolution à 11.0.25. [GHSA-p9q2-3w37-w9wr](https://github.com/advisories/GHSA-p9q2-3w37-w9wr)

L’audit de la PR #75 signale `js-yaml` 4.3.2 sur la chaîne ESLint. Une surcharge pnpm limitée à `@eslint/eslintrc` fixe cette résolution à 4.3.3. [GHSA-2xrw-5p2q-h55j](https://github.com/advisories/GHSA-2xrw-5p2q-h55j)

## Phase 1, réseau Compose

LP1-04 isole PostgreSQL et MinIO sur le réseau de données, Redis dans le réseau cache et n8n dans le réseau d’automatisation. Les services internes ne publient aucun port. Le Web et l’API gardent leurs points d’entrée de bouclage. L’accès distant repose sur un tunnel SSH via le VPN privé de l’hôte. [Topologie et procédure](developpement-local.md#réseau-et-accès-privé)

GitHub Actions a construit les images originales depuis le checkout et démarré le socle avec Redis. Le profil n8n a atteint l’état `healthy` après transfert d’un workflow fictif de PostgreSQL vers SQLite. Les données métier de LifePilot restent dans PostgreSQL. [Preuves CI sur la PR #64](https://github.com/Nairolf138/Life_Pilot/pull/64/checks)

Le manifeste de l’image MinIO d’origine renvoie HTTP 401 dans le Cloud et sur le runner GitHub. Le profil privé accepte désormais l’image Silo optionnelle avec un digest vérifié dans Docker Hub et publié par son mainteneur. [Version Silo](https://github.com/pgsty/silo/releases/tag/RELEASE.2026-11-12T00-00-00Z)

La CI de la PR #65 démarre le profil sur un volume vierge. Le service documentaire écrit et relit un fichier fictif, vérifie son empreinte et refuse l’accès depuis un autre compte et la lecture S3 anonyme. La sauvegarde inclut le document exporté par `mcli`. L’adoption de volumes historiques et le chemin VPN/SSH sur l’hôte cible restent à vérifier. [Preuves CI sur la PR #65](https://github.com/Nairolf138/Life_Pilot/pull/65/checks)


La configuration OpenSSH de référence restreint le compte de tunnel aux deux destinations de bouclage. Sur le Cloud, un démon OpenSSH jetable a permis les deux requêtes HTTP de test et refusé une destination TCP supplémentaire, une redirection inverse et un shell. Le job Réseau Compose rejoue ce scénario avec les conteneurs Web et API. L’accès VPN, la politique d’entrée et la configuration effective du serveur SSH restent à vérifier sur l’hôte cible. [Procédure et contrôle OpenSSH](developpement-local.md#accès-distant-depuis-le-vpn)

## Phase 1, confirmations de l’assistant

LP1-05 traite la confirmation de création de rappel avec un jeton aléatoire valable cinq minutes, lié au compte et à l’action. PostgreSQL consomme le jeton dans la transaction qui écrit le rappel. [Contrat des routes](security.md#porte-g1-et-assistant-finance-first)

Les tests HTTP sur PostgreSQL utilisent deux comptes fictifs. Ils couvrent l’authentification, les refus entre comptes, les modifications du motif et des paramètres, l’expiration, le rejeu, la concurrence et le retour arrière lors d’un échec d’écriture. Les tests de migration couvrent le démarrage vierge et le passage au nouveau schéma après adoption d’une copie historique. Les autres contrôles de LP1-05 et la porte G1 restent ouverts. [Tests des confirmations](../tests/integration/test_assistant_confirmations.py)

## Phase 1, clé de signature JWT

LP1-05 rend obligatoire une clé de signature explicite pour démarrer l’API. Les tests chargent le point d’entrée FastAPI dans des processus isolés avec des configurations fictives. Ils vérifient le refus d’une clé absente, vide, composée d’espaces ou trop courte et le démarrage avec une clé valide. Les tests de rotation vérifient le rejet des anciens jetons d’accès et de rafraîchissement et l’acceptation des nouveaux. [Tests de configuration](../apps/api/tests/security/test_jwt_settings.py) et [tests des jetons](../apps/api/tests/security/test_auth_tokens.py)

## Phase 1, audit des connexions

Les tests HTTP sur PostgreSQL vérifient la persistance du résultat d’une connexion réussie et des refus pour un mauvais mot de passe ou un compte inconnu. Ils contrôlent la corrélation des événements, les champs de contenu vides et l’absence de jeton en cas d’échec d’écriture du journal. La migration conserve les événements historiques. La revue des droits sur le journal et la couverture des autres actions sensibles font toujours partie de LP1-05. [Tests des connexions](../tests/integration/test_login_audit.py)

## Phase 1, débit des routes d’authentification

Les tests HTTP sur PostgreSQL vérifient les quotas de connexion et de rafraîchissement, les réponses HTTP 429 avec `Retry-After`, le partage des compteurs entre instances, l’isolation entre adresses et la remise à zéro après expiration. Le job Réseau Compose teste le quota de connexion sur l’Uvicorn réellement démarré, avec des en-têtes de proxy synthétiques. [Contrat d’authentification](security.md#authentification) et [tests des quotas](../tests/integration/test_auth_rate_limits.py)

## Phase 1, contrôles des fichiers documentaires

Les tests HTTP sur PostgreSQL et stockage local couvrent les deux routes de dépôt documentaire. Ils vérifient les rejets avant stockage, dont les corps multipart trop volumineux envoyés en flux et les pièces jointes dont le contenu ne correspond pas au format PDF attendu par n8n. Les tests de téléchargement couvrent le propriétaire, le refus aux autres utilisateurs et la détection d’un contenu modifié. Les tests utilisent des documents fictifs et une requête locale simulant l’appel de n8n. [Contrôles des fichiers](security.md#stockage-des-documents-et-fichiers-privés) et [tests de dépôt et de téléchargement](../tests/integration/test_document_file_controls.py)

## Phase 1, audit des téléchargements privés

Les tests HTTP sur PostgreSQL et stockage local vérifient l’écriture d’un événement corrélé pour le téléchargement autorisé, le refus à un autre compte et la détection d’un fichier altéré. Une panne d’écriture simulée par PostgreSQL empêche l’envoi du document. La migration préserve les anciens événements. [Règles d’audit](security.md#audit-trail) et [tests des téléchargements](../tests/integration/test_document_file_controls.py)

## Phase 1, droits PostgreSQL du journal d’audit

Le mode Compose restreint sépare la connexion de l’API du compte propriétaire du schéma. Les tests HTTP, dont le parcours financier synthétique complet, s’exécutent sous le rôle restreint. Les tests SQL contrôlent l’insertion d’événements, la consultation par le propriétaire du schéma, le refus de lecture et de modification par le rôle applicatif et l’attribution des horodatages par PostgreSQL. [Installation et mise à jour](developpement-local.md#séparer-les-droits-postgresql-de-lapi-et-des-migrations) et [tests des droits](../tests/integration/test_audit_permissions.py)

## Phase 1, audit des consultations documentaires

Les tests HTTP sur PostgreSQL vérifient la corrélation des consultations de listes et de détails, l’isolation entre comptes et le refus d’envoyer les métadonnées quand le journal est indisponible. Les lectures de fichiers destinées à l’extraction sont tracées avec leur résultat, y compris un refus intercompte et un appel n8n simulé. Le journal conserve les identifiants techniques, l’horodatage et le résultat. Des documents fictifs sont utilisés dans ces scénarios. [Règles d’audit](security.md#audit-trail) et [tests des consultations](../tests/integration/test_document_file_controls.py)

## Phase 1, sauvegarde du stockage local

LP1-06 couvre la sauvegarde chiffrée de PostgreSQL et du volume documentaire par défaut. Le scénario Compose crée deux projets indépendants et restaure les données fictives dans une cible vierge. Il contrôle les montants décimaux, les devises, la date et la provenance de transaction, le lien entre facture et transaction et le téléchargement du fichier avec vérification de son empreinte. Il teste les refus d’une archive altérée, d’une base déjà initialisée et d’un volume documentaire rempli. [Test de restauration](../tests/check_local_backup.sh)

La copie chiffrée sur un stockage hors machine, la restauration complète de n8n et la répétition de la procédure de mise à jour et de retour arrière sur l’hôte cible restent à vérifier. [Procédure de restauration locale et retour arrière](developpement-local.md#sauvegarder-et-restaurer-le-stockage-local)
