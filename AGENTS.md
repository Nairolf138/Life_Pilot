# Instructions de développement LifePilot

- Lire `README.md`, `docs/roadmap.md`, `docs/current-state.md`, `docs/decisions/0001-finance-first.md`, `docs/finance-reliability.md` et `docs/security.md` avant toute modification.
- La roadmap active prime sur le séquencement historique du cahier des charges. Commencer par le premier ticket P0 non validé, ne pas sauter une porte sans décision explicite et documentée.
- Préserver les fonctions existantes ; petites PR verticales, pas de refonte globale ni nouvelles verticales administratives avant G3.
- Ne jamais déclarer une intégration opérationnelle sur la présence d'une interface ou d'un test mock. Distinguer données de test, collecte réelle, recalcul et fraîcheur.
- Toute intégration financière est en lecture seule. Aucun ordre, retrait, virement, télédéclaration ou résiliation automatique ; aucune clé réelle dans Git, logs, tests ou CI. Ne pas demander de partager de secrets dans une issue.
- Calculs et autorisations dans les services métier ; LLM facultatif, sans accès SQL arbitraire, outils typés et données minimisées. n8n ne remplace pas PostgreSQL.
- Chaque PR : expliquer ticket et périmètre, migrations/rollback si pertinent, tests exécutés et résultats, limitations, preuves de sortie, documentation mise à jour. Signaler les tests non exécutés et les blocages.
- Pour toute évolution sensible des données financières, consulter le contrat de fiabilité et ajouter des cas positifs/négatifs. Préférer fixtures fictives aux données personnelles.
- Pas de connexion réelle ou exposition Internet avant G1 ; ensuite essais réels uniquement avec autorisation et environnement privé.
