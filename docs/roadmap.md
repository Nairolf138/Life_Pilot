# Roadmap active — LifePilot (finance-first)

Décision du 3 décembre 2026. Cette feuille de route remplace l'ancien séquencement par modules, sans supprimer les exigences fonctionnelles historiques. Cible initiale : usage personnel auto-hébergé en France. Aucune phase n'est déclarée terminée sur la seule présence de code.

## Règles d'exécution

- P0 : blocage de la confiance, de la sécurité ou de la livraison. P1 : nécessaire à la phase. P2 : amélioration différable.
- Développer par petites PR verticales (migration, service, API, interface minimale, tests et documentation), avec critères vérifiables.
- Ne pas élargir le périmètre administratif pendant les phases 1–3 ; préserver les fonctions existantes, corriger les régressions et n'ajouter que les dépendances nécessaires.
- Chaque porte de sortie exige une preuve (CI, rapport de test, scénario manuel documenté). Les tests sur comptes réels restent volontaires, privés et après validation sécurité.
- Tout blocage externe reste explicite : un import manuel est un mode dégradé, pas une synchronisation réussie. Ne pas contourner les règles des fournisseurs.

## Phase 1 — Socle fiable et sécurité (P0, prochaine livraison)

- [x] LP1-01 : inventorier les dépendances et verrouiller versions/lockfiles ; Dockerfiles API/Web, configuration Compose cohérente, démarrage avec healthchecks ; secrets de développement uniquement. [Vérifications du socle local](current-state.md#phase-1-socle-local)
- [x] LP1-02 : migrations SQL ordonnées, reproductibles et vérifiées sur base vierge et existante ; examiner les préfixes 002 en double ; stratégie sans perte des données. [Preuves de migration et d’adoption](current-state.md#phase-1-adoption-des-bases-historiques)
- [x] LP1-03 : CI lint/typecheck/build, tests unitaires, intégration PostgreSQL et contrôles de sécurité ; données synthétiques, aucune clé réelle dans CI. [Contrôles CI et résultats](current-state.md#phase-1-dépendances-et-intégration-continue)
- [ ] LP1-04 : isoler PostgreSQL/Redis/MinIO/n8n sur réseau privé ; exposer uniquement les points d'entrée nécessaires via TLS/VPN ; désactiver les réglages obsolètes et verrouiller les images. [Configuration et vérifications](current-state.md#phase-1-réseau-compose). Profil S3 optionnel vérifié sur un volume vierge et tunnel OpenSSH testé en environnement isolé. Accès VPN sur l’hôte cible à valider.
- [ ] LP1-05 : authentification, autorisation par utilisateur, secrets, audit, rate limiting, contrôle fichiers ; jetons de confirmation HMAC ou opaques, expirables, à usage unique et liés à l'action. [Confirmations de l’assistant](current-state.md#phase-1-confirmations-de-lassistant), [clé de signature JWT](current-state.md#phase-1-clé-de-signature-jwt), [audit des connexions](current-state.md#phase-1-audit-des-connexions), [débit des routes d’authentification](current-state.md#phase-1-débit-des-routes-dauthentification), [contrôles des fichiers documentaires](current-state.md#phase-1-contrôles-des-fichiers-documentaires), [audit des téléchargements privés](current-state.md#phase-1-audit-des-téléchargements-privés), [droits PostgreSQL du journal d’audit](current-state.md#phase-1-droits-postgresql-du-journal-daudit) et [audit des consultations documentaires](current-state.md#phase-1-audit-des-consultations-documentaires).
- [ ] LP1-06 : sauvegarde chiffrée hors machine, restauration testée en environnement isolé, procédure de mise à jour et de rollback. [Scénario de restauration du stockage local](current-state.md#phase-1-sauvegarde-du-stockage-local).
- [ ] LP1-07 : réutiliser le flux existant CSV → transaction → facture → tableau de bord comme test de non-régression.

**Porte G1 :** installation documentée depuis un clone vierge, démarrage et migrations réussis, CI verte, test bout en bout synthétique, restauration démontrée, revue de sécurité et réseau réussie. Aucun vrai compte avant G1.

## Phase 2 — Connectivité financière réelle (P0)

- [ ] LP2-01 : valider l'éligibilité, la couverture Crédit Mutuel (et établissement exact), les coûts et les conditions du fournisseur Open Banking. Enable Banking est le premier candidat ; GoCardless reste un adaptateur historique tant qu'il n'est pas validé. Prévoir fallback CSV et décision documentée.
- [ ] LP2-02 : consentements, callback vérifié, révocation, expiration et renouvellement, comptes/soldes/transactions bancaires, pagination, reprise et déduplication.
- [ ] LP2-03 : Binance officiel lecture seule : soldes, historique accessible, positions et prix ; préciser les produits supportés et les données non couvertes.
- [ ] LP2-04 : eToro officiel lecture seule : portefeuille, cash, positions, P&L, levier et données nécessaires aux CFD si disponibles ; fallback import explicite.
- [ ] LP2-05 : registre des connexions, provenance par lot, date de dernière collecte réussie par compte, date de cours, erreurs et données périmées ; ne jamais rafraîchir un horodatage de marché par un simple recalcul local.
- [ ] LP2-06 : jobs de synchronisation idempotents, retries bornés, backoff/rate limits, verrouillage des synchronisations concurrentes, journal des exécutions et notifications d'échec.
- [ ] LP2-07 : UI de connexion, état, dernier succès, resynchronisation manuelle et révocation ; tests simulés puis test réel privé pour chaque fournisseur retenu.

**Porte G2 :** un cycle complet répété pour chaque source ciblée, sans doublons ni permissions d'écriture ; résultats rapprochés avec les sources à date équivalente, écarts justifiés. Si une source est inaccessible, consigner le blocage et le fallback ; la couverture automatique de cette source reste incomplète.

## Phase 3 — Moteur financier complet (P0)

- [ ] LP3-01 : définir les soldes, passifs, crédits, échéanciers, capital restant dû, intérêts et remboursements ; prévoir saisie et import d'échéancier si données bancaires absentes.
- [ ] LP3-02 : normaliser devises et conversions FX datées, conserver valeur originale, taux, source et fraîcheur ; Decimal/NUMERIC et arrondis explicites.
- [ ] LP3-03 : consolider cash, placements, dettes, comptes multidevises, actifs manuels et equity des brokers sans double comptage ; traiter les CFD via l'equity réelle et afficher exposition/levier/marge séparément.
- [ ] LP3-04 : fiabiliser revenus/dépenses, virements internes, remboursements, frais, transferts crypto/broker et rapprochements ; distinguer inconnus et zéros.
- [ ] LP3-05 : snapshots historiques reproductibles, patrimoine net, allocation, variation, flux et performances avec limites explicites.
- [ ] LP3-06 : budgets personnalisables, dépenses récurrentes, capacité d'épargne, objectifs, calendrier des sorties et prévision de trésorerie à 30/90 jours avec hypothèses modifiables.
- [ ] LP3-07 : tests de référence sur dettes, USD/EUR, devises manquantes, transferts, CFD, positions courtes, frais, données périmées, doublons ; validation UI de complétude et rapprochement.

**Porte G3 :** tableau financier réconcilié à une date donnée, chiffres déterministes et traçables, dettes et FX corrects, écarts explicites, aucune valeur inconnue présentée comme zéro, aucune equity additionnée deux fois. Voir [contrat financier](finance-reliability.md).

## Phase 4 — Assistant intelligent et MCP (P1)

- [ ] LP4-01 : conserver les règles et services SQL comme outils métier typés et autorisés ; requêtes structurées, périodes et sources explicites.
- [ ] LP4-02 : adapter LLM multifournisseur (local et distant optionnels) avec minimisation des données, budgets, délais, gestion des erreurs et mode sans IA.
- [ ] LP4-03 : questions libres, appels d'outils en lecture seule, citations internes (identifiants, dates et sources), faits/estimations/hypothèses séparés, refus de conclure en cas de données insuffisantes.
- [ ] LP4-04 : recherche documentaire simple d'abord ; évaluer pgvector si le besoin est prouvé, Qdrant seulement avec justification ; protection contre injection de prompt dans documents/emails.
- [ ] LP4-05 : serveur MCP authentifié et à scopes réduits, lecture seule au départ ; valider compatibilité et accès réel des clients, sans exposer de base ni d'identifiants.
- [ ] LP4-06 : jeux d'évaluation : budget, dette, projet immobilier, anomalie, question ambiguë, source manquante, injection, isolation interutilisateur. Aucun ordre financier ni envoi administratif.

**Porte G4 :** réponses vérifiables sur un jeu de référence, calculs issus des services, erreurs et lacunes annoncées, contrôles d'accès testés, fonctionnement sans LLM préservé.

## Phase 5 — Proactivité utile (P1)

- [ ] LP5-01 : moteur d'événements déterministe : anomalies, changement de tarif, solde prévisionnel, dépassement de budget, données périmées, consentement et échéances.
- [ ] LP5-02 : synthèse hebdomadaire/mensuelle calculée, IA facultative pour reformulation ; seuils personnels, explications et liens aux sources.
- [ ] LP5-03 : déduplication, cooldown, acquittement, priorités, fuseau utilisateur, plage de silence, notification de récupération ; journal d'envoi et retries.
- [ ] LP5-04 : n8n et canaux autorisés (email, puis autres sur besoin), notifications sans données sensibles par défaut ; tester erreurs et redémarrages.

**Porte G5 :** scénarios déclenchés automatiquement et observables, pas de spam ni perte silencieuse, désactivation par utilisateur, alertes rejouables en test.

## Phase 6 — Expérience et consolidation administrative (P2)

- [ ] LP6-01 : UX responsive/PWA mobile, dashboard avec fraîcheur et couverture, navigation et accessibilité ; pas de réécriture frontend sans besoin.
- [ ] LP6-02 : consolider les flux Gmail/documents/factures, contrats, véhicule et fiscalité existants ; versionner règles fiscales et validation humaine.
- [ ] LP6-03 : intégration Home Assistant optionnelle via événements minimaux, sans exiger d'accès aux montants détaillés.
- [ ] LP6-04 : essai personnel durable, retour utilisateur, réduction du bruit, documentation de maintenance ; évaluer les coûts et la consommation VPS.
- [ ] LP6-05 : si commercialisation envisagée, étude séparée sécurité, RGPD, obligations réglementaires, contrats fournisseurs, modèle économique et isolation multi-utilisateur.

**Porte G6 :** utilisation quotidienne sur mobile et desktop, flux administratifs non régressés, sauvegardes et suivi opérationnels, défauts connus documentés.

## Définition de terminé

Critères de sortie respectés, tests positifs et négatifs, pas de placeholder présenté comme fonctionnel, documentation et migration à jour, provenance et fraîcheur visibles, sécurité vérifiée, stratégie de récupération. Toute exception documentée avec risque, propriétaire et issue ; jamais de contournement des portes P0.
