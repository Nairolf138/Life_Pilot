# LifePilot

Assistant personnel administratif et financier, auto-hébergé et proactif. LifePilot réunit les comptes bancaires, crédits, investissements, documents, contrats et échéances pour répondre à une question : **où en suis-je et que dois-je anticiper ?**

## Cap produit

La priorité est désormais une tranche verticale financière fiable, utilisée quotidiennement par une seule personne, avant d'étendre les modules administratifs. LifePilot n'est ni un courtier, ni une banque, ni un conseiller financier réglementé. Il ne passe aucun ordre ni virement, ne télédéclare pas et ne résilie rien automatiquement.

- Source de vérité : données vérifiables, datées, rapprochées et corrigibles.
- Finance : comptes, soldes, dépenses, crédits, Binance, eToro, patrimoine net et prévision de trésorerie.
- Administration : factures, contrats, véhicule, justificatifs et préparation fiscale ; fonctions existantes préservées.
- IA : explication des résultats métier, réponses contextualisées et propositions, jamais calcul financier faisant autorité ni action externe autonome.
- Proactivité : synthèses utiles et alertes rares, dédupliquées, configurables et explicables.
- Confidentialité : lecture seule externe, auto-hébergement, secrets hors Git, données minimales envoyées aux fournisseurs IA avec consentement.

## État du dépôt

Audit statique du 3 décembre 2026 sur main, avant cette réorientation. La présence d'un fichier ne prouve pas qu'un flux fonctionne en production.

| Domaine | État observé |
| --- | --- |
| API FastAPI, interface Next.js, SQL | Implémentations présentes ; déploiement complet à valider |
| Imports CSV, catégorisation, synthèses mensuelles | Services et tests présents |
| Documents, OCR, rapprochements, contrats, véhicules, fiscalité | Implémentations partielles à préserver et tester |
| Banque, Binance, eToro | Interfaces de connecteurs ; méthodes externes non implémentées |
| Patrimoine net | Agrégat partiel ; dettes et conversion FX à traiter |
| Assistant | Réponses SQL/règles structurées ; pas de LLM intégré constaté |
| Notifications | Services et workflows présents ; exécution périodique réelle à valider |
| Production | Bloquée jusqu'à validation des critères de la phase 1 |

Voir [l'état technique détaillé](docs/current-state.md).

## Architecture

Monolithe modulaire : Next.js + FastAPI + PostgreSQL ; MinIO pour les fichiers si nécessaire ; Redis/workers pour les traitements longs lorsque justifiés ; n8n pour l'orchestration externe. PostgreSQL demeure la source de vérité. Les fournisseurs de données et de modèles IA sont interchangeables derrière des interfaces. La recherche vectorielle est reportée ; pgvector sera évalué avant d'introduire Qdrant.

## Développement

Le dépôt contient déjà `apps/web`, `apps/api`, `database/migrations`, `workflows/n8n`, `scripts` et `tests`. Prérequis cibles : Node LTS/pnpm, Python (voir `apps/api/pyproject.toml`), Docker Compose, PostgreSQL. Copier `.env.example` dans un fichier local non versionné et utiliser uniquement des secrets de développement et des fixtures fictives.

**Ne pas considérer `docker compose up --build` comme opérationnel tant que les Dockerfiles, migrations et tests de démarrage n'ont pas été validés. Ne pas connecter de vrais comptes ni exposer la stack sur Internet avant le passage des portes de sécurité.** La phase 1 doit fournir une procédure reproductible et vérifiée.

## Documents de référence

- [Roadmap active et critères de sortie](docs/roadmap.md) : ordre de développement normatif.
- [Architecture](docs/architecture.md) et [décisions finance-first](docs/decisions/0001-finance-first.md).
- [Contrat de fiabilité financière](docs/finance-reliability.md).
- [Sécurité](docs/security.md), [modèle de données](docs/data-model.md), [workflows n8n](docs/workflows-n8n.md).
- [Cahier des charges historique](CAHIER_DES_CHARGES_LIFEPILOT_ADMIN.md) : exigences métier conservées ; les nouvelles décisions et la roadmap priment pour le séquencement et les choix techniques.
- [Consignes de contribution](AGENTS.md).

## Prochaine étape

Terminer la phase 1 : rendre la stack démarrable, testable, sauvegardable et sûre, puis livrer les connecteurs un par un avec données de test et preuves de synchronisation réelle. Aucune nouvelle verticale administrative avant la validation des phases 1 à 3, sauf correction ou dépendance indispensable.
