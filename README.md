# TMM reverse engineering

Reconstruction fonctionnelle, en Pine Script v6, de l'indicateur TradingView « The Market Maker by Chicago » (TMM1 « The Map » et TMM2 « The Feed »), à partir du guide public et de mesures sur données réelles. Aucune ligne du script original (protégé) n'est reprise.

| Fichier | Rôle |
|---|---|
| `FlowMap_RE_TMM1.pine` | Équivalent de TMM1 : niveaux acheteurs / vendeurs, flow score, fill count, niveaux MTF, déclenchements de stops, panneau True Price (delta cumulé) |
| `FlowFeed_RE_TMM2.pine` | Équivalent de TMM2 : participants par bougie (25 lignes), Private Auctions, tableau des transactions à chaque mise à jour (Flow identique à l'original), TMA, CS |
| `ANALYSE_reverse_engineering.md` | Analyse complète, hypothèses et résultats des comparaisons sur données réelles (sections 5 bis à 5 duodecies), journal de la session autonome du 28-29/11 et **bilan final avec les mesures par élément (section 7)** |
| `comparaison/compare.py` | Script de comparaison hors ligne (non utilisé, voir sa note) |

**État au 29/11/2026 10:55** : Flow Map `77f02e0813e1`, Flow Feed `ef6e10867e7b`. Aspect visuel et tableau ≈ 95 % de l'original, signaux ≈ 80-85 % (détail et reste à faire : section 7 de l'analyse).

**Installation** : TradingView > Pine Editor > coller un fichier > *Add to chart*. Graphique 1 minute recommandé ; le moteur Live a besoin d'un marché ouvert.

*Usage éducatif. Pas un conseil financier.*
