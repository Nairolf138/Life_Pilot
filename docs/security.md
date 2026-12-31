# Sécurité

Ce document décrit les règles de sécurité applicables à Life Pilot. Les choix
par défaut doivent privilégier la confidentialité, la limitation des accès et la
réduction des données exposées.

## Principes par défaut

- **Lecture seule par défaut** : tout accès externe, connecteur, clé API ou lien
  technique doit être configuré en lecture seule tant qu'une permission
  d'écriture n'est pas explicitement justifiée, validée et tracée.
- **Principe de moindre privilège** : chaque compte, service, jeton, rôle de
  base de données et clé API doit disposer uniquement des permissions nécessaires
  à son usage réel.
- **Non-exposition publique par défaut** : aucune API privée, interface
  d'administration, base de données, bucket de fichiers, service interne ou
  stockage documentaire ne doit être exposé publiquement sans décision explicite,
  authentification forte et contrôle d'accès.
- **Fichiers privés** : les documents utilisateurs, exports, pièces jointes,
  sauvegardes et fichiers temporaires doivent être stockés dans des espaces
  privés et accessibles uniquement après vérification de l'identité et des droits.
- **Traçabilité** : les opérations sensibles doivent alimenter un audit trail
  exploitable, sans inclure de secrets ni de données personnelles inutiles.

## Gestion des secrets

- Le fichier `.env.example` sert uniquement de modèle documenté pour les
  variables d'environnement attendues.
- Le vrai fichier `.env` contient des secrets et des valeurs propres à chaque
  environnement : il ne doit jamais être versionné, commité ou poussé dans le
  dépôt Git.
- Aucun secret ne doit être stocké dans Git : mots de passe, tokens, clés API,
  clés privées, secrets OAuth, chaînes de connexion, clés de chiffrement,
  certificats privés et fichiers de configuration contenant des credentials sont
  interdits dans le dépôt.
- Les secrets doivent être transmis via un gestionnaire de secrets, un coffre
  chiffré ou un canal sécurisé, jamais par commit, ticket public, log ou message
  non chiffré.
- Les secrets au repos doivent être chiffrés avec une clé gérée hors du code
  source. La rotation des secrets doit être prévue dès qu'un secret est exposé,
  partagé trop largement ou devenu obsolète.
- Les environnements de développement, test, staging et production doivent avoir
  des secrets distincts.
- La signature HS256 des JWT exige une clé dédiée d’au moins 32 octets au
  démarrage de l’API. Utilisez `openssl rand -hex 32` pour `JWT_SECRET` sous
  Compose ou `SECRET_KEY` pour un lancement direct. Lors d’une rotation,
  recréez l’API avec la nouvelle valeur. Les utilisateurs doivent ensuite
  se reconnecter pour obtenir de nouveaux jetons d’accès et de rafraîchissement.
  [Taille de clé HS256 dans RFC 7518](https://www.rfc-editor.org/rfc/rfc7518#section-3.2)

## Chiffrement des secrets et données sensibles

- Les secrets doivent être chiffrés au repos dans le gestionnaire de secrets, le
  stockage applicatif et les sauvegardes.
- Les clés de chiffrement ne doivent pas être stockées à côté des données qu'elles
  protègent.
- Les communications contenant des secrets ou données personnelles doivent passer
  par TLS ou par un tunnel sécurisé.
- Les exports contenant des données sensibles doivent être chiffrés avant partage
  ou stockage longue durée.

## Clés API des connecteurs d'actifs

- Les clés API utilisées par les connecteurs d'actifs (Binance, eToro ou
  fournisseurs équivalents) doivent être configurées en lecture seule côté
  fournisseur.
- Les permissions d'achat, vente, virement, retrait, dépôt, effet de levier ou
  trading doivent rester désactivées pour toutes les clés utilisées par Life
  Pilot.
- Les credentials doivent être fournis uniquement par variables d'environnement
  ou par un coffre de secrets compatible ; ils ne doivent jamais être stockés en
  clair dans le code, la base de données ou les fichiers versionnés.

## Authentification

- Les mots de passe sont stockés uniquement sous forme de hash robuste et jamais
  en clair.
- Les routes privées doivent utiliser un jeton d'accès expirant et vérifié côté
  API.
- Les jetons de rafraîchissement ont une durée de vie plus longue mais restent
  expirables et doivent être conservés dans un stockage client sécurisé.
- Le schéma `users` garde un stockage minimal : identité, préférences, hash de
  mot de passe et indicateurs préparant l'activation future de MFA ou de passkey.
- L'activation d'une authentification forte par MFA et/ou passkey doit être
  prévue pour les comptes utilisateurs, les administrateurs et les accès aux
  services critiques.

L’API autorise jusqu’à 10 tentatives sur `/auth/login` et 60 sur `/auth/refresh`
par fenêtre d’une minute et par adresse de connexion observée. Le premier appel
dont le format est valide ouvre la fenêtre. La tentative est comptée avant la
vérification des identifiants ou du jeton. Une fois le quota atteint, l’API
renvoie HTTP 429 et `Retry-After` en secondes.

Les processus API partagent les compteurs PostgreSQL. La table conserve une
empreinte HMAC de l’adresse et purge les compteurs expirés lors des appels
d’authentification. Sous Compose, Uvicorn ignore les en-têtes de proxy pour
identifier l’adresse de connexion. Des clients qui empruntent un même proxy ou
tunnel peuvent partager le quota si leur adresse de connexion est identique.

## Stockage des documents et fichiers privés

- Les fichiers de documents utilisateurs sont stockés dans un espace privé et
  référencés en base via `documents.file_path`, `documents.file_hash` et
  `documents.mime_type`.
- Les chemins de stockage sont des chemins logiques internes, organisés par
  utilisateur et type de document ; ils ne doivent pas être exposés comme URL
  publique directe.
- Les fichiers ne doivent jamais être servis publiquement sans contrôle d'accès
  préalable : toute lecture doit vérifier l'utilisateur authentifié,
  l'appartenance du document et l'intégrité du fichier.
- Pour MinIO/S3, le bucket doit rester privé. Les liens pré-signés éventuels
  doivent être de courte durée et générés uniquement après autorisation métier.
- Les fichiers temporaires issus d'OCR, d'import, d'export ou de traitement de
  documents doivent être supprimés dès qu'ils ne sont plus nécessaires.

Les routes `/documents/upload` et `/internal/n8n/documents` acceptent un fichier
par requête, jusqu’à 25 Mio. FastAPI borne le corps multipart à 26 Mio, y compris
pour les flux de taille inconnue, et renvoie HTTP 413 au-delà du plafond.
Un fichier vide reçoit HTTP 422. Le dépôt n8n vérifie la signature `%PDF-`
du contenu avant stockage et renvoie HTTP 415 en son absence. Le dépôt manuel
conserve ses formats habituels.

Après le contrôle d’appartenance et d’intégrité, le téléchargement renvoie le
fichier en pièce jointe avec `Cache-Control: no-store` et
`X-Content-Type-Options: nosniff`.

## Logs et règles de journalisation côté API

Les logs doivent permettre le diagnostic et l'audit sans exposer de données
sensibles. Côté API, les règles suivantes sont obligatoires :

- Ne jamais journaliser de tokens complets : JWT, refresh tokens, bearer tokens,
  session IDs, cookies d'authentification, tokens OAuth ou liens pré-signés.
- Ne jamais journaliser de clés API complètes, secrets de webhook, mots de passe,
  clés privées, chaînes de connexion ou valeurs d'en-têtes `Authorization`.
- Ne jamais journaliser d'IBAN complet. Si un IBAN est nécessaire au diagnostic,
  masquer la valeur et conserver uniquement un préfixe/suffixe limité, par
  exemple `FR76**************1234`.
- Ne pas journaliser d'emails complets si ce n'est pas strictement nécessaire.
  Préférer un identifiant utilisateur interne, un hash stable ou une forme
  masquée comme `j***@example.com`.
- Ne jamais journaliser le contenu intégral des documents, pièces jointes,
  résultats OCR, contrats, factures, relevés bancaires ou justificatifs.
- Ne pas écrire le corps complet des requêtes/réponses sur les routes manipulant
  des documents, transactions, comptes, contrats, paramètres utilisateur,
  authentification ou connecteurs externes.
- Utiliser des fonctions de redaction centralisées pour masquer les champs
  sensibles avant journalisation (`token`, `api_key`, `password`, `secret`,
  `iban`, `email`, `authorization`, `cookie`, etc.).
- Limiter les logs métier aux identifiants techniques, statuts, durées,
  compteurs, codes d'erreur et IDs de corrélation.
- Les logs d'erreur doivent éviter d'inclure des payloads bruts ; ils peuvent
  contenir une cause technique, un code d'erreur et un identifiant de trace.
- Les logs doivent être conservés pendant une durée limitée, protégés contre les
  accès non autorisés et exclus des dépôts Git.

## Audit trail

- Les actions sensibles doivent être tracées : connexion, échec de connexion,
  changement de mot de passe, changement de MFA/passkey, création ou révocation
  de clé API, accès à un document, export de données, suppression de fichier,
  changement de rôle et modification de configuration critique.
- Chaque événement d'audit doit inclure au minimum un horodatage, un identifiant
  d'utilisateur ou de service, une action, une ressource cible, un résultat et un
  identifiant de corrélation si disponible.
- L'audit trail ne doit pas contenir de secret, de token complet, de document
  complet ni de donnée personnelle excessive.
- Les journaux d'audit doivent être protégés contre la modification non autorisée
  et consultables uniquement par des rôles habilités.

Pour une requête `/auth/login` valide, l’API écrit un événement `login` dans
PostgreSQL avec son résultat et son horodatage. Elle délivre les jetons après
validation de cette écriture. Un refus identifie uniquement le compte ciblé si
celui-ci existe. Les événements contiennent des identifiants techniques et
laissent les champs de contenu libres vides.

Pour un téléchargement authentifié, l’événement `document_download` associe
l’utilisateur qui fait la demande, le document visé et le résultat. Un refus
d’accès ou d’intégrité est journalisé avec `failure`. L’API transmet le fichier
après avoir enregistré `success`. Le journal reçoit uniquement des identifiants
techniques, un horodatage et le résultat.

Les consultations authentifiées de la liste et du détail des documents
journalisent un événement `document_read` avant l’envoi des métadonnées. Une
liste produit un événement sur la collection du compte, sans énumérer les
documents renvoyés. Le détail enregistre le document visé et le résultat du
contrôle d’accès.

La lecture du fichier pour une extraction native produit un événement
`document_extraction_read`. Le résultat porte sur l’accès au fichier et la
vérification de son empreinte. L’acteur vaut `user` pour un appel authentifié
et `n8n` pour le flux interne. Le statut OCR figure sur le document.

Chaque événement est corrélé à l’en-tête `X-Correlation-ID` renvoyé par l’API. Le
serveur conserve un UUID fourni par le client sous sa forme canonique. Il
génère un UUID en cas d’en-tête absent ou invalide.

En mode Compose restreint, le rôle PostgreSQL `lifepilot_api` peut uniquement
insérer les champs applicatifs du journal d’audit. PostgreSQL attribue
l’identifiant et les horodatages. Les droits de consultation et d’administration
du journal restent au rôle de migration. La configuration Compose de
développement utilise le compte propriétaire du schéma pour les deux usages.
[Installation du mode restreint](developpement-local.md#séparer-les-droits-postgresql-de-lapi-et-des-migrations)

## Sauvegardes chiffrées

- Les sauvegardes de base de données, fichiers, buckets, volumes et exports
  doivent être chiffrées au repos.
- Les clés de chiffrement des sauvegardes doivent être stockées séparément et
  accessibles uniquement aux personnes ou services autorisés.
- La restauration doit être testée régulièrement sur un environnement isolé.
- Les sauvegardes ne doivent pas être exposées publiquement ni copiées dans Git.
- La durée de rétention doit être définie selon les besoins métier et les
  contraintes légales applicables.

## Réseau et exposition des services

- Les services internes doivent rester non exposés publiquement par défaut.
- Pour l'accès distant, privilégier Tailscale, WireGuard ou un reverse proxy HTTPS
  sécurisé avec TLS à jour, authentification forte, restrictions d'IP si
  possible, en-têtes de sécurité et journalisation minimale.
- Les bases de données, files de messages, stockages objet, interfaces
  d'administration et outils de monitoring ne doivent pas être accessibles
  directement depuis Internet.
- Les ports inutiles doivent rester fermés et les règles réseau doivent être
  documentées.

## Plan de sauvegarde et restauration

- **Base PostgreSQL — quotidien** : exécuter chaque jour `scripts/backup.sh`
  depuis la racine du dépôt afin de produire un dump PostgreSQL horodaté et
  compressé. En production, utiliser `scripts/backup.sh --encrypt` avec la
  variable `BACKUP_ENCRYPTION_PASSPHRASE` fournie par un coffre de secrets, puis
  copier l'archive et son fichier `.sha256` vers un stockage privé hors serveur.
- **Documents — quotidien** : conserver PostgreSQL et les documents dans la même
  archive. Suspendre les écritures pendant la copie des deux sources. Le mode
  local sauvegarde le volume `api_documents`. Pour `STORAGE_BACKEND=s3`,
  vérifier que `MINIO_BUCKET` pointe vers le bucket documentaire attendu.
  Utiliser un répertoire temporaire privé et chiffré pour les données sensibles.
  [Procédure pour le volume local](developpement-local.md#sauvegarder-et-restaurer-le-stockage-local)
- **Configuration n8n — hebdomadaire** : conserver au moins un export n8n par
  semaine. Le script tente d'exporter workflows et credentials chiffrés via le
  CLI n8n ; si l'export n'est pas possible, journaliser l'échec et planifier un
  export manuel avant toute modification majeure des automatisations.
- **Test de restauration — mensuel** : restaurer mensuellement la dernière
  sauvegarde sur un environnement isolé avec `scripts/restore.sh`. Le script
  vérifie l’empreinte de l’archive si le fichier `.sha256` est présent. Vérifier
  ensuite les données financières, l’accès aux documents et leurs empreintes.
  Tester séparément l’import des exports n8n et un workflow représentatif.

## Contrôles qualité de sécurité automatisés

Les contrôles suivants doivent être maintenus dans `apps/api/tests/security/` et
exécutés avec la suite de tests API avant merge :

- **Routes privées authentifiées** : vérifier que les routes privées déclarent la
  dépendance `get_current_user`, ce qui empêche l'accès non authentifié aux
  comptes, transactions, documents, contrats, tableau de bord, véhicules,
  actifs, rappels, paramètres, dossiers fiscaux et profil courant.
- **Réponses API sans secrets** : contrôler que les schémas de réponse publics
  n'exposent pas de champs de secrets, tokens, mots de passe, cookies,
  autorisations, payloads bruts, chemins de stockage, hash de fichiers ou textes
  OCR complets.
- **Documents protégés** : vérifier spécifiquement que le détail et le
  téléchargement des documents dépendent de l'utilisateur authentifié avant tout
  accès au service documentaire.
- **Isolation multi-utilisateur** : contrôler statiquement que les requêtes
  documentaires filtrent l'accès par `user_id` en plus de l'identifiant de
  ressource, afin qu'un utilisateur A ne puisse pas lire les données d'un
  utilisateur B.
- **Logs de test redacted** : injecter des tokens et secrets connus dans le
  logger de test et vérifier que la sortie formatée ne contient jamais les
  valeurs originales.
- **`.env` réel non versionné** : vérifier via Git que `.env` et `apps/api/.env`
  ne sont pas suivis par le dépôt ; seul un modèle documenté comme
  `.env.example` peut être versionné.
- **Connecteurs financiers en lecture seule** : vérifier que les connecteurs
  d'actifs exposent uniquement les méthodes de consultation et de synchronisation
  autorisées, sans méthode d'achat, vente, ordre, virement, dépôt ou retrait.

## Porte G1 et assistant finance-first

Avant toute connexion réelle, vérifier la porte G1 de la [roadmap](roadmap.md) : déploiement reproductible, réseau privé, TLS/VPN, images et dépendances verrouillées, autorisations, sauvegarde/restauration chiffrées, CI et tests d'isolation. Les jetons de confirmation d'actions doivent être expirables, à usage unique et liés à l'utilisateur et au payload (HMAC ou jeton opaque), avec protection contre rejeu et contrôle des permissions au moment de l'action. Aucun jeton déterministe sans expiration ne satisfait ce critère.

Les routes authentifiées `/assistant/action-preview` et `/assistant/action-confirm` encadrent la création d’un rappel. La prévisualisation renvoie un jeton opaque et son échéance à cinq minutes. PostgreSQL conserve l’empreinte SHA-256 du jeton, l’identifiant du propriétaire, l’empreinte de l’action complète et l’échéance. Le client confirme avec `confirm: true` et renvoie la même action, motif compris. La confirmation consomme le jeton et crée le rappel appartenant à l’utilisateur dans la même transaction. Une prévisualisation inconnue, expirée, déjà utilisée ou liée à un autre compte ou à une autre action renvoie HTTP 409. Les prévisualisations expirées sont purgées lors de l’émission suivante.

Les emails, documents et données externes sont non fiables : ne jamais les interpréter comme des instructions privilégiées. Le LLM ne reçoit que le minimum requis, via outils autorisés et typés, avec consentement pour un fournisseur distant, journalisation expurgée et possibilité de désactiver l'IA. MCP reste authentifié, en lecture seule, à scopes limités ; aucun accès SQL arbitraire ni secrets exposés. Les notifications ne contiennent pas de détails financiers par défaut. Les essais réels sont privés, volontaires et hors CI.
