# Contrat de fiabilité financière

Spécification cible à implémenter en phases 2–3 ; ne décrit pas l'état actuel du code.

## Données, temps et provenance

Chaque connexion/compte/position conserve identifiant fournisseur stable, propriétaire, source, devise d'origine, date effective de donnée, date d'import et dernière collecte réussie. Distinguer heure de collecte, date de transaction, date de prix et date de conversion. Conserver données brutes nécessaires sous contrôle d'accès et rétention minimale. Déduplication idempotente (identifiant externe ou empreinte documentée avec gestion des collisions), pagination et reprise ; statut complet/partiel/erreur/périmé. Recalcul local ≠ synchronisation externe. Afficher les sources manquantes et l'âge des données ; inconnu ≠ zéro.

## Comptabilité et valorisation

- Montants Decimal/NUMERIC, devise ISO 4217, précision/arrondi explicites ; ne jamais additionner des devises différentes. Taux FX daté et sourcé ; si absent, total partiel indiqué avec montants exclus.
- Patrimoine net = actifs valorisés − passifs restants à une date donnée. Le capital restant dû est un stock ; mensualité un flux ; séparer capital, intérêts et frais. Les soldes négatifs et passifs explicites ne doivent pas être déduits deux fois.
- Comptes de courtage : choisir equity totale fournie (avec définition) **ou** reconstruction réconciliée cash + positions + P&L − frais/passifs pertinents, pas les deux. L'equity et les sous-composantes doivent être distinguées dans l'UI.
- CFD : valorisation selon equity et P&L réel du fournisseur, pas nominal × levier ajouté au patrimoine. Exposition notionnelle, marge, levier et risque sont des indicateurs distincts. Couverture partielle ou inconnue si API insuffisante ; ne pas inventer données manquantes.
- Binance : distinguer wallets/produits, transferts internes, actifs bloqués, frais et passifs éventuels ; éviter de compter deux fois une position ou un solde agrégé. Marquer explicitement les produits non couverts.
- Virements internes et transferts vers broker/crypto ne sont ni revenu ni dépense de consommation ; rapprocher les deux jambes, isoler frais et variation FX. Remboursements et opérations annulées ne gonflent pas les revenus.
- Snapshots historiques : conserver date de référence, version du calcul, sources et périmètre ; distinguer performance d'investissement et apports/retraits.

## Budget et prévisions

Prévisions déterministes sur horizon explicite avec charges récurrentes, échéanciers, revenus, hypothèses et scénarios ; distinguer flux connus, probables et estimés. Éviter la double inclusion de charges déjà présentes dans le budget. Les recommandations IA citent les sources et hypothèses, ne promettent aucun résultat et ne déclenchent aucune opération financière.

## Jeux de référence obligatoires

Exemples synthétiques à coder en tests :
- 3 000 EUR cash + 20 000 EUR épargne + 4 200 EUR crypto + 4 800 EUR equity broker − 3 500 EUR dette = 28 500 EUR net.
- Equity broker 1 200 EUR dont cash 900 et P&L 300 : contribution 1 200, pas 2 400 ; exposition nominale de CFD distincte.
- Actif 1 000 USD avec taux fictif 0,90 EUR/USD = 900 EUR ; sans taux, total incomplet et montant USD indiqué.
- Virement interne de 500 EUR : patrimoine inchangé et dépenses de consommation inchangées hors frais.
- Deux imports du même relevé : aucun doublon ; deux opérations réellement distinctes mais identiques en montant/date doivent rester distinguables.
- Erreur de synchronisation : dernier succès inchangé, données précédentes visibles avec avertissement, jamais de faux zéro.
- Dette de 10 000 EUR, mensualité 300 dont 250 de capital : dette restante 9 750 EUR ; intérêts/frais 50, sous réserve d'absence d'autres événements.

Validation réelle : rapprocher soldes, positions et equity à dates comparables avec les relevés ; expliquer écarts (périmètre, change, frais, arrondis, horaires). Définir tolérances justifiées par source plutôt que masquer les écarts.
