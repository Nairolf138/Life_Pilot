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
