# ADR 0001 — Priorité finance-first et assistant proactif

Statut : accepté comme direction de développement proposée ; implémentation progressive selon la roadmap. Date : 2026-12-03.

## Contexte

Les services administratifs et financiers sont déjà ébauchés, mais les connecteurs, le patrimoine net, le déploiement et le LLM sont incomplets. La valeur utilisateur dépend de données complètes et fiables avant la multiplication des fonctions. Cible : particulier français auto-hébergé, pas une plateforme commerciale multi-tenant à ce stade.

## Décisions

1. Monolithe modulaire existant conservé (Next.js/FastAPI/PostgreSQL). Pas de réécriture. MinIO conservé pour documents si nécessaire ; Redis/workers uniquement si besoin justifié ; utiliser le n8n existant via réseau privé avec identifiants distincts.
2. Connecteurs externes derrière contrats stables, en lecture seule. Enable Banking candidat prioritaire après validation de l'accès personnel, des banques, des conditions et des coûts ; GoCardless non supposé accessible aux nouveaux utilisateurs. Binance et eToro via API officielles et clés lecture seule ; import CSV/manual comme fallback explicite.
3. PostgreSQL source de vérité ; calculs financiers déterministes, provenance et fraîcheur, passifs, FX, gestion de la marge et non-double-comptage. Voir contrat financier.
4. LLM facultatif, derrière une interface multifournisseur. Il interprète les outils métiers, ne fait pas autorité sur les montants. MCP en lecture seule, authentifié, après stabilisation du moteur financier.
5. Recherche SQL/documentaire en premier ; pgvector à évaluer avant Qdrant. Qdrant n'est plus un prérequis, introduction soumise à un ADR motivé.
6. n8n orchestre les déclenchements externes, notifications et flux documentaires, mais ne porte pas la logique financière ni l'état métier. Proactivité déterministe et synthèses explicables.
7. Geler les nouvelles verticales administratives jusqu'à G3, sans supprimer les fonctions présentes. Préparation fiscale manuelle et validée ; pas de trading, virement, télédéclaration, résiliation ni scraping de portail protégé.
8. Usage personnel d'abord, sécurité avant connexion réelle. Toute commercialisation fera l'objet d'une étude réglementaire, contractuelle, économique et technique distincte.

## Conséquences

Prioriser la fiabilité et les tests plutôt que l'étendue. Reporter des fonctionnalités séduisantes (agents autonomes, recherche vectorielle dédiée, intégration domotique riche). Garder une alternative sans IA et sans synchronisation automatique. Mesurer la mémoire et le coût réel sur l'infrastructure cible ; aucun fournisseur gratuit ou support CFD n'est garanti avant validation.

La [roadmap active](../roadmap.md) fixe le séquencement et les portes de sortie. Le cahier des charges historique reste la référence métier pour les exigences non remplacées.
