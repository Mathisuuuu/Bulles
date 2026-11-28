# The Market Maker (by Chicago) - reverse engineering

*Analyse du 28/11/2026. Sources : le guide officiel (PDF, 17 pages), la documentation Pine Script v6 (TradingView), la page Whop publique, et une recherche sur TradingView.*

> **Méthode et limites.** Les deux scripts (TMM1 et TMM2) sont publiés en **invite-only** sur TradingView : le code source est protégé et n'apparaît pas dans la recherche publique (aucun résultat pour « The Market Maker by Chicago » ni pour « TMM1 »). Rien n'a été décompilé ni contourné. Ce document part de ce que le guide décrit et de ce que Pine Script **permet techniquement**, puis en déduit la mécanique la plus probable. Chaque formule des scripts `.pine` fournis est une **hypothèse** : elle reproduit le comportement décrit, mais pas forcément le code exact.

---

## 1. Ce que TradingView permet réellement (le cadre)

C'est le point clé du reverse engineering : un script Pine ne peut utiliser que les données que TradingView lui donne.

| Donnée | Disponible en Pine ? | Conséquence pour TMM |
|---|---|---|
| Carnet d'ordres (DOM / Level 2) | **Non** | Les « ordres en attente » de TMM1 ne viennent **pas** du carnet. Ce sont des zones **déduites** du prix et du volume passés. |
| Bid / ask, côté agresseur réel | **Non** | Le « delta » est **reconstruit** (règle du tick sur des données intrabar). C'est une approximation, pas l'agresseur réel. |
| OHLCV des bougies inférieures | Oui (`request.security_lower_tf`) | Base du delta par bougie et des bougies TPC. Les TF en secondes exigent un plan Premium+. |
| Mises à jour temps réel, une par une | Oui (`varip`) | Permet de capter « transaction par transaction » en direct. Mais **rien** n'est conservé au rechargement et **rien** ne marche en replay. |
| Footprint (volume acheteur / vendeur par niveau de prix) | Oui depuis **janvier 2026** (`request.footprint()`), **Premium / Ultimate uniquement** | Fonctionne sur l'historique et en replay. |
| Machine learning lourd | Très limité (temps d'exécution et mémoire plafonnés) | « 13 modèles en parallèle » n'est pas vérifiable et peu compatible avec ces limites. |

## 2. Les indices décisifs dans le guide

1. **Les deux moteurs de TMM2 correspondent exactement à deux techniques Pine.**
   - *Live Engine* : « tous les plans », « temps réel pur », « pas assez de stockage », « inutilisable en replay », « message d'info quand le marché est fermé ». C'est la signature de `varip` : on capte chaque mise à jour en direct, mais l'historique disparaît au rechargement.
   - *Alternate Engine* : « Premium et au-dessus seulement », « plus de stockage », « utilisable en replay ». C'est la signature de `request.footprint()`, réservé aux plans Premium et Ultimate. **Confirmé sur TradingView** : la liste des fonctions de TMM2 contient `request.footprint` et aucune requête `request.security` (section 4 bis), ce qui écarte aussi la variante intrabar en secondes.
2. **TMM1 « alimente un panneau sous le graphique »** tout en dessinant des niveaux sur les prix. En Pine, un script est soit superposé, soit en panneau. La seule façon de faire les deux est un script **en panneau** qui dessine sur le prix avec `force_overlay = true`.
3. **« Visual Order > Bring to Front » obligatoire** pour voir les participants : le script original ne règle pas `behind_chart = false` (paramètre qui règle ce problème dans le code).
4. **TPC : « calcule uniquement les participants actifs, l'absorption passive est exclue »** : c'est la définition même du delta (volume au marché uniquement). La TPC est donc presque certainement un **CVD en bougies** (delta cumulé).
5. **Tableau de bord** : les prix vont de tick en tick (6700, 6700.75, 6701…) et un « TMA: 3.75 » sur ES en 1 minute, ce qui correspond à l'ordre de grandeur d'un ATR 1 minute.
6. **Les numéros des participants** (151, 199, -313, -106…) sont positifs en vert, négatifs en rouge : c'est un **delta net par niveau de prix**, et « Max Buyers / Max Sellers » est le niveau au delta maximal / minimal.

## 3. Reconstruction composant par composant

### TMM1 - The Map

| Composant | Ce que dit le guide | Mécanique la plus probable (implémentée) |
|---|---|---|
| **Niveaux acheteurs / vendeurs** | Où les gros intervenants placent leurs ordres, et leur force | **Mesuré sur l'original (section 5 quinquies)** : zone = range exact d'une bougie à petit corps et longue mèche. Elle devient acheteuse ou vendeuse selon le côté où le prix sort, et disparaît quand une clôture passe au-delà du bord opposé. |
| **Flow Score** | 1-9 faible, 10-99 normal, 100+ fort | `10 × volume entre la naissance et la confirmation ÷ volume moyen des 20 bougies précédentes`. Exact sur le cas observé en direct (113), faux sur les niveaux anciens : partie non décodée. |
| **Fill Count** | Nombre de fois testé, absent = intact | Nombre de **retours du prix** dans la zone (une entrée = +1), confirmé en direct. Clôture au-delà du bord opposé = zone supprimée. |
| **Niveaux gris** | Combat acheteurs / vendeurs, attendre la direction | **Mesuré** : toute nouvelle zone est grise (« en formation ») jusqu'à ce que le prix en sorte. Ce n'est pas une bougie à gros volume. |
| **Icônes** | ◇ intact 100+, ◆ testé 100+, ⧉ overlap intact, ■ overlap testé | Reproduit tel quel. **Overlap** = un niveau du TF courant recouvre un niveau MTF actif du même côté. |
| **Priorité** | 1 : overlap intact ou 300+ intact ; 2 : 100+ intact ; 3 : 10-99 intact | Reproduit (taille du label + infobulle). |
| **Niveaux MTF** | Bord pointillé = début, plein = fin, label grisé = non respecté | Même détection sur 3m / 5m / 15m / 1H / 4H, sans repaint (`[1]` + `lookahead_on`), affichée en **colonne à droite** des prix comme sur les captures. Grisé = clôture au-delà du bord opposé. |
| **Stop Loss Triggers** | Rouge au-dessus : vendeurs stoppés ; vert en dessous : acheteurs stoppés | **Mesuré** : ⛔ sur bougie haussière qui casse vers le haut, ✳️ sur bougie baissière qui casse vers le bas. Implémenté comme la cassure d'un niveau vendeur ou acheteur. |
| **True Price Comparison** | Participants actifs seulement ; divergence couleur TPC / bougie réelle | **Décodé sur l'original (section 5 quater)** : clôture = VWAP intrabar, ouverture = clôture précédente, couleur = VWAP en hausse ou en baisse. Mode par défaut « VWAP (original) ». Autre mode, « Delta cumulé » : **bougies de delta cumulé** (ouverture = CVD précédent, mèches = extrêmes intrabar). Delta de chaque bougie intrabar = volume × (clôture − ouverture) / (haut − bas), méthode mesurée la meilleure contre le vrai delta (section 5 ter). TPC rouge + bougie verte = absorption haussière, et l'inverse. |
| **Règles personnelles** | Texte libre affiché sur le graphique | `input.text_area` + tableau. |
| **Presets de couleurs** | Les couleurs manuelles ne s'appliquent qu'en mode « Customize » | Reproduit. |
| **« 18-23 étapes calibrées par marché »** | Pile de validation par marché | Le plus plausible : un **jeu de paramètres par type d'actif** (futures, actions, crypto, forex), lu via `syminfo.type`. Reproduit (« Profil de marché »). |

### TMM2 - The Feed

| Composant | Ce que dit le guide | Mécanique la plus probable (implémentée) |
|---|---|---|
| **Candlestick Participants** | Les participants les plus forts à chaque niveau de prix de la bougie | Footprint maison : volume classé acheteur / vendeur, **regroupé en 25 lignes égales sur le range de la bougie** (mesuré, section 5 bis). Max acheteurs = ligne au plus gros volume acheteur, max vendeurs = ligne au plus gros volume vendeur. |
| **Live Engine** | Tous plans, temps réel, pas de replay | `varip` : à chaque mise à jour, `dv = volume − volume précédent`, classé par la **règle du tick** (hausse = acheteur, baisse = vendeur). |
| **Alternate Engine** | Premium+, replay possible | `request.footprint(ticks_par_ligne, 70, seuil_imbalance)`. |
| **In-Depth / Simplified / Ultra** | Tous les niveaux / seulement max acheteurs-vendeurs + PA / max seulement | Reproduit. Taille des bulles = magnitude relative à la moyenne récente. |
| **Private Auctions** | « Cachées du carnet », puis respectées au retour ; vert / rouge / bleu (accord) ; estompée = touchée une fois ; disparaît = réconciliée | Sans accès au carnet, l'hypothèse la plus cohérente est : **niveaux sautés à l'intérieur de la bougie** (aucun ou presque aucun échange, d'où « invisibles » au passage : *single prints*, vides de liquidité). Le prix tend à revenir les combler. **Bleu** = les lignes juste au-dessus **et** juste en dessous du vide ont un delta dans le même sens (« les deux côtés sont d'accord »). Variante proposée : **imbalances empilées** du footprint. |
| **Live Transaction Flow** | Fond vert / rouge = qui mène ; police verte / rouge = divergence | **Mesuré** : une ligne toutes les 10 s ; fond = sens du prix depuis la ligne précédente (vert hausse, rouge baisse, **gris inchangé**). Police verte / rouge = divergence prix contre delta de la tranche. Colonne Flow de l'original non décodée ; la mienne affiche le volume des 10 s. Mode « transactions notables » conservé en option. |
| **TMA** | Mouvement le plus probable pour le range actuel ; SL ≥ 1× ; TP1/2/3 = 1/2/3× | **Mesuré : ATR(14) × 1, tronqué au tick** (écart max 0,01 avec l'original sur 58 relevés). Échelle SL / TP optionnelle. |
| **CS arrow** | Structure courte haussière / baissière | Cassure du dernier **micro-pivot** (2 barres de chaque côté par défaut). |

## 4. Ce qui relève du marketing

- **« Premier indicateur d'orderflow dans TradingView »** : des footprints et CVD intrabar existaient déjà en open source, et TradingView a ajouté `request.footprint()` en janvier 2026.
- **« 13 modèles de machine learning en parallèle » et « 18-23 étapes »** : invérifiable. Les limites d'exécution de Pine rendent un vrai ensemble de modèles très improbable. Le plus plausible : des filtres à seuils et des paramètres par marché.
- **« Ordres en attente », « cachés du carnet »** : Pine n'a pas accès au carnet d'ordres. Ce sont des zones **inférées** du volume et du prix.
- **Delta « réel »** : c'est une classification approchée. En temps réel, TradingView agrège plusieurs trades par mise à jour, donc la règle du tick se trompe régulièrement. Le footprint natif de TradingView classe lui aussi le volume « selon l'action des prix intrabar », pas selon le bid/ask réel.

## 4 bis. Ce que montre l'original sur TradingView (réglages lus le 28/11/2026)

Lecture seule de la liste des réglages des deux indicateurs installés sur le compte, sans rien modifier. Les scripts sont protégés : on voit les réglages et l'affichage, pas le code.

| Constat | Ce que ça confirme ou change |
|---|---|
| **Aucun paramètre d'algorithme exposé** (pas de longueur de pivot, de seuil de volume, de période d'ATR) | Le calibrage est **codé en dur**, très probablement par marché. Cela va dans le sens des « préréglages par marché » plutôt que des « 13 modèles ». Mon champ *Profil* (Auto / Futures / Actions / Crypto / Forex / CFD) joue ce rôle. |
| **TMM1 n'a qu'un seul tracé, nommé « True Price »** | Confirme que le TPC est un `plotcandle` du delta cumulé (CVD). Tout le reste (niveaux, MTF, SL triggers) est dessiné en boîtes / lignes / labels sur le prix, donc avec `force_overlay`. |
| **TMM2 n'a aucun tracé**, seulement des dessins | Confirme que participants, PA, dashboard et TMA sont des labels / boîtes / tableau, pas des séries. |
| **MTF de 1 min à 1 jour** | J'ai étendu mon script de 5 à **7 emplacements** : 1 (désactivé), 3, 5, 15, 60, 240 (désactivé) et D (désactivé). |
| **Sensibilité des PA à 3 niveaux** | Remplace mes deux réglages numériques par un choix Sensible / Normal / Moins sensible, qui fixe le seuil de vide (0,25 / 0,15 / 0,06) et le nombre min d'imbalances empilées (2 / 3 / 4). |
| **Transparences des PA 85 et 93** (normale / après contact) | Valeurs reprises telles quelles et rendues réglables. |
| **Couleur « Neutre »** | Ajoutée au mode In-Depth pour les lignes à delta nul (avant, elles étaient comptées comme acheteuses). |
| **Couleurs « Buy / Sell Gradient »** | La colonne Flow du dashboard utilise maintenant un dégradé selon la taille relative de la transaction. |
| **8 champs séparés pour les règles** | Je garde **un seul champ multiligne** (`input.text_area`), plus simple et sans limite fixe. Différence assumée. |
| **TMA = 12,5 sur ES en 5 min** | Ordre de grandeur cohérent avec un ATR arrondi au tick (3,75 en 1 min dans le guide). |
| **TMM1 original : « Script takes too long to calculate »** sur ce compte | L'original dépasse la limite de temps de calcul du plan Basic (0,5 s) **dans toutes les configurations testées** : NDQ et BTCUSDT, du 1 min au mensuel (une centaine de barres), avec « Fast calculation » activé, et même avec TPC, triggers, niveaux en formation et vendeurs désactivés. Le coût est donc fixe, indépendant de l'historique. **Sur ce compte, TMM1 n'affiche jamais rien.** Mon Flow Map, lui, tourne dans la limite. |

**Fonctions utilisées par les originaux.** TradingView joint à chaque script la liste publique des familles de fonctions qu'il utilise (`pineFeatures`), sans le code :

| Script | Familles utilisées | Ce qu'on en tire |
|---|---|---|
| TMM1 | indicator, plot, str, array, ta, math, line, box, label, table, **request.security**, type | Pas de footprint. Des requêtes d'autres unités de temps (MTF, et peut-être des données intrabar : voir la réserve ci-dessous). Pas d'alertes. |
| TMM2 | indicator, str, array, ta, math, line, box, label, table, **request.footprint**, type, méthodes | **Confirme le moteur alternatif = `request.footprint()`**. Aucune requête `request.security` ni intrabar : le moteur Live ne peut donc venir que de `varip` (tick par tick). Aucun tracé, pas d'alertes. |

*Réserve vérifiée* : mon Flow Feed, qui n'utilise que `request.security_lower_tf`, apparaît lui aussi sous « request.security ». Cette liste ne distingue donc pas les deux fonctions. Pour TMM2, l'absence totale de « request.security » reste concluante. Pour TMM1, on ne peut pas savoir s'il lit des bougies intrabar.

**Contraintes du compte (plan Basic)** :
- **2 indicateurs maximum par graphique**, et les deux places sont prises par les originaux. Pour utiliser mes scripts, il faut retirer les originaux (ou les mettre sur un autre graphique).
- Le moteur **Footprint** (`request.footprint`) exige Premium ou Ultimate : sur ce compte, utiliser le moteur Live ou Intrabar.

## 5. Fichiers fournis

| Fichier | Rôle |
|---|---|
| `FlowMap_RE_TMM1.pine` | Équivalent de TMM1 : niveaux + flow score + fills + niveaux gris + MTF + overlaps + Stop Loss Triggers + panneau TPC + règles personnelles. Script en panneau qui dessine sur le prix (`force_overlay`). |
| `FlowFeed_RE_TMM2.pine` | Équivalent de TMM2 : participants par bougie (3 moteurs, 3 modes d'affichage), Private Auctions, dashboard des transactions, TMA, CS. Superposé, `behind_chart = false`. |

**Installation** : TradingView > Pine Editor > coller le fichier > *Add to chart*. Pour la fidélité maximale, faites comme dans le guide : graphique 1 minute, TMM1 avec tous les MTF, TMM2 en moteur Live.

**État de vérification (28/11/2026)** : les deux fichiers, dans leur version exacte (empreintes SHA-1 `25666e39ad2a` pour TMM1 et `fe6088254ff4` pour TMM2, versions alignées après les parallèles des sections 5 bis à 5 quinquies), passent le compilateur Pine v6 de TradingView avec **0 erreur et 0 avertissement**. Contrôle du contrôle : une erreur volontaire ajoutée au code est bien signalée, puis disparaît une fois retirée.

**Test sur graphique** (BTCUSDT 5 min, plan Basic, les deux scripts ensemble, originaux retirés le temps du test puis remis avec des réglages identiques) :

| Élément | Résultat |
|---|---|
| Flow Map : calcul complet | OK, aucune erreur d'exécution, dans la limite de temps du plan Basic |
| Niveaux acheteurs / vendeurs, scores, icônes, fills | Affichés. Les labels sont à 12 barres à droite du prix : il faut laisser de la marge à droite du graphique ou cocher « Labels plus proches » |
| Colonne MTF | Affichée (15m et 1H sur un graphique 5 min ; les TF inférieurs ou égaux au graphique sont ignorés) |
| True Price (CVD en bougies), divergences, SL triggers | Affichés dans le panneau et sur le prix |
| Flow Feed, moteur Live | OK : bulle du participant sur la bougie en cours, dashboard Transaction / Flow alimenté en direct, TMA et CS |
| Flow Feed, moteur Intrabar + In-Depth | OK : valeurs par ligne de prix sur les 150 dernières bougies (lisibles en zoomant) |
| Flow Feed, moteur Footprint | Erreur claire de TradingView sur Basic : « volume footprints … only Premium and Ultimate ». Comportement attendu |

**Bug trouvé et corrigé pendant le test** : la colonne Flow et les valeurs In-Depth affichaient « 0 » en crypto, car `format.volume` arrondit à l'entier et les volumes BTC sont fractionnaires (0,05 BTC). Ajout d'une fonction `f_vol` qui garde des décimales sous 100. Vérifié en direct : 1.56, 1.28, 0.9606.

Rien n'a été enregistré sur le compte TradingView : la liste des scripts personnels est vide.

**À savoir** :
- Le moteur **Live** n'affiche rien sur l'historique : c'est normal, c'est la même contrainte que l'original. Laissez tourner en marché ouvert.
- Le moteur **Footprint** exige Premium ou Ultimate. Si votre plan est inférieur et que TMM2 refuse de se charger, supprimez le bloc marqué « Moteur Footprint ».
- Les réglages par défaut sont des points de départ, pas des paramètres optimisés.

## 5 bis. Parallèle sur données réelles (BTCUSDT 1 min, 28/11/2026)

**Montage.** TMM2 original (moteur Live) et Flow Feed sur le même graphique BINANCE:BTCUSDT 1 min, marché ouvert, plan Basic (TMM1 retiré le temps du test, puis remis). Un enregistreur dans la page relève toutes les secondes les bulles et le tableau des deux indicateurs, la TMA, et chaque mise à jour de prix envoyée par TradingView (environ 50 par minute).

**Vérité terrain.** Les transactions publiques de Binance (`aggTrades`) donnent le **vrai côté agresseur** de chaque transaction. L'horloge du PC (15,8 s de retard sur la bourse) est corrigée. Contrôle : le volume de chaque bougie TradingView est égal à la somme des transactions Binance, sur 27 bougies sur 27. Les deux indicateurs voient donc exactement le même flux.

### Ce que fait l'original (décodé par la mesure)

| Élément | Résultat | Solidité |
|---|---|---|
| **TMA** | ATR(14) × 1, **tronqué** au tick | Écart ≤ 0,01 sur 58 relevés |
| **Tableau : cadence** | Une ligne toutes les **10 s**, calée sur l'horloge (:00, :10, :20…). Prix = dernier prix | Constant sur 2 captures |
| **Tableau : fond** | **Vert si le prix a monté depuis la ligne précédente, rouge s'il a baissé, gris s'il n'a pas bougé** | **221 lignes sur 221** |
| **Tableau : police** | Verte seulement sur une hausse, rouge seulement sur une baisse. La condition exacte n'est pas trouvée (ni le delta réel, ni la variation de Flow ne l'expliquent) | Partiel |
| **Tableau : Flow** | Entiers de 3 à 835 qui varient en douceur. Ne correspond ni au volume, ni au delta, ni au nombre de transactions sur 10 à 60 s, ni aux cumuls de la bougie. Faible corrélation négative avec un RSI / stochastique du prix (−0,4) | **Non décodé** |
| **Bulles : grille** | **25 lignes égales sur le range de la bougie** | 28 positions sur 30 tombent sur cette grille |
| **Bulles : valeur** | **Volume de la ligne arrondi à l'entier**. D'où les égalités (« Max Sellers: 1 » à trois endroits sur la même bougie) | Fort |
| **Bulles : côté** | Volume classé par la **règle du tick** sur les mises à jour TradingView | Fort (voir la justesse ci-dessous) |

### Justesse des deux indicateurs contre Binance

| Mesure | Original | Flow Feed avant | Flow Feed après |
|---|---|---|---|
| Couleur du tableau = vrai sens du delta sur la période | 69 % | 67 % | même règle que l'original |
| Bulle sur la vraie ligne au plus gros volume du côté annoncé : rang moyen sur 25 (1 = parfait) | 5,6 (capture 2) ; 8,2 (test final) | 11 (≈ hasard) | **4,3** (simulation) ; **5,2** (test final) |
| Bulle sur la bonne ligne exacte | 5 / 18 ; 3 / 25 | 1 / 30 | **11 / 20** ; **5 / 20** |

Pour comparaison, la règle du tick appliquée à chaque mise à jour TradingView donne le bon côté pour 64 % des mises à jour et 75 % du volume. C'est le même niveau que l'original. **Un indicateur qui lirait le carnet d'ordres ou le vrai côté des transactions serait proche de 100 %.**

### Flow Feed aligné (empreinte `fe6088254ff4`) testé en direct à côté de l'original (10 bougies)

| Élément | Résultat |
|---|---|
| Bulles : même ligne que l'original | **11 sur 19** (13 sur 19 à une ligne près) |
| Bulles : valeur | Notre valeur arrondie = celle de l'original dans 11 cas sur 19 (ex. 3,99 → 4 ; 3,03 → 3) |
| Tableau | Une ligne toutes les 10 s, fond gris quand le prix n'a pas bougé. Même prix que la ligne de l'original (au tick près) dans la majorité des cas, même couleur 24 fois sur 36 |
| TMA | Identique sur 27 relevés sur 31 (les 4 autres comparent deux instants différents d'une bougie en cours) |
| Compilation | 0 erreur, 0 avertissement |

Écarts restants assumés : nous gardons les décimales (l'original arrondit à l'entier, ce qui crée des égalités et de fausses bulles multiples) ; la colonne Flow affiche le volume des 10 s (celle de l'original n'est pas décodée) ; le mode « transactions notables » reste disponible en option.

### Ce que ça dit de la théorie du carnet d'ordres

- Les bulles de l'original se trompent de ligne aussi souvent qu'une règle du tick, et leurs valeurs sont des volumes arrondis.
- Notre version, qui n'utilise que les données accessibles en Pine (prix et volume à chaque mise à jour), retombe sur **les mêmes lignes et les mêmes valeurs** que l'original dans la majorité des cas.
- Conclusion : rien n'indique un accès au carnet d'ordres. Les bulles s'expliquent entièrement par le volume classé selon le sens du prix.

## 5 ter. TMM1 : parallèle sur données réelles (28/11/2026)

**Pas de côte à côte possible avec l'original sur ce compte.** TMM1 original n'a calculé dans aucune configuration (voir section 4 bis). Les captures du guide ne suffisent pas non plus : NQ en basse résolution, sans date ni heure, donc impossible de recharger le même moment. Le parallèle a donc porté sur **notre Flow Map contre la vérité terrain** : le volume acheteur agressif (*taker buy*) que Binance publie pour chaque bougie, soit le vrai delta de chaque bougie.

**Données** : 5 760 bougies 1 min de BTCUSDT (4 jours, 24 au 28/11/2026), regroupées en 5 min, 15 min et 1 h. Les données TradingView de BINANCE:BTCUSDT sont exactement celles de Binance (section 5 bis).

### Quelle méthode de delta colle le mieux au vrai delta ?

Corrélation entre le delta estimé de chaque bougie et le vrai delta. Seules des méthodes calculables en Pine sur le plan Basic (bougies intrabar ≥ 1 min) ont été testées :

| Méthode (par bougie intrabar) | 1 min | 5 min | 15 min | 1 h |
|---|---|---|---|---|
| Direction de la bougie (ancienne méthode du Flow Map) | 0,35 | 0,34 | 0,33 | 0,25 |
| CLV (ancien repli sans intrabar) | 0,29 | 0,24 | 0,22 | 0,02 |
| BVC (classification par volume, López de Prado) | 0,41 | 0,42 | 0,38 | **0,28** |
| **Corps / range** : volume × (clôture − ouverture) / (haut − bas) | **0,47** | **0,46** | **0,41** | 0,27 |

Le Flow Map utilise désormais **corps / range** (choix « Méthode du delta », l'ancienne méthode reste disponible). Vérifié sur le graphique : le delta calculé par le script est **identique** à la simulation sur 397 bougies 5 min (écart 0), avec une corrélation de **0,46** au vrai delta et le bon signe dans **66 %** des bougies.

Le flux temps réel (règle du tick sur les mises à jour, comme le moteur Live de TMM2) ne fait pas mieux sur la bougie en cours : 0,81 contre 0,83 pour corps / range (10 bougies 1 min).

### Ce que le prix et le volume ne peuvent pas voir

| Signal du guide | Réalité (vrai delta) | Meilleure détection possible en Pine (plan Basic) |
|---|---|---|
| **TPC opposée à la bougie** (absorption) | 32 % des bougies 1 min, 37 % des 5 min | En 1 min : quasi jamais détectée (au plus 6 sur 5 760), car le delta ne peut venir que de la bougie elle-même. En 5 min : 160 alertes, justes à 55-59 % (presque pile ou face) |
| **Niveaux gris** (gros volume, delta équilibré) | 21 % des bougies 1 min à gros volume | Ancienne méthode : **jamais** en 1 min (0 sur 505). Corps / range : 65 alertes, justes à 28 %, à peine mieux que le hasard |

Ces limites valent aussi pour l'original : sa liste de fonctions ne contient ni footprint ni données temps réel spéciales (section 4 bis), donc il ne dispose pas de plus d'information que nous. Pour mesurer vraiment l'absorption, il faut le vrai côté des transactions (footprint Premium+, bougies en secondes, ou un flux externe comme celui de Binance).

## 5 quater. TMM1 original contre Flow Map, côte à côte (plan Essential, 28/11/2026)

Avec le plan Essential (40 s de calcul au lieu de 0,5 s), **TMM1 original calcule** sur BTCUSDT 1, 5 et 15 min. Réglages vérifiés identiques à ceux de la section 4 bis (MTF tous désactivés, triggers « Icon Pair 1 », TPC activée, calcul rapide désactivé).

### La TPC n'est pas un delta : c'est un VWAP

Les quatre séries de la TPC (ouverture, haut, bas, clôture) ont été lues sur environ 300 bougies par unité de temps et confrontées aux bougies réelles et aux bougies 1 min de Binance :

| Élément | Formule trouvée | Précision |
|---|---|---|
| Ouverture | clôture TPC précédente | 301 / 302 |
| Couleur | vert si clôture TPC > ouverture TPC | 302 / 302 |
| Clôture, graphique 1 min | 0,494 × haut + 0,506 × bas | exacte (écart max 7·10⁻¹² sur 301 bougies) |
| Clôture, 5 min | VWAP des bougies 1 min, chacune au point 0,494 H + 0,506 L | R² = 0,9998, écart moyen 0,34 % du range |
| Bas, 1 min | 0,246 × haut + 0,754 × bas | exacte |
| Haut, 1 min | 0,742 (ou 0,738) × haut + reste × bas | deux régimes, écart ≤ 0,004 × range |
| Haut et bas, 5 min | **non décodés exactement**. Meilleure forme : VWAP ± 0,86 × semi-écart-type conditionnel du volume | écart moyen ≈ 4 % du range |

Conséquences :
- **Graphique 1 min** : l'intrabar est aussi en 1 min, donc une seule bougie. La TPC n'est alors qu'une transformation fixe du haut et du bas. Elle **ne contient aucune information de flux** : la couleur dit seulement si le milieu de la bougie monte ou descend.
- **Unités plus grandes** : la couleur dit si le **VWAP de la bougie** monte ou descend par rapport au VWAP de la bougie précédente. Le « participants actifs seulement » du guide ne correspond à rien de mesurable : aucun côté acheteur ou vendeur n'intervient.

### Justesse contre le vrai delta Binance (299 bougies 5 min)

| Mesure | TMM1 original | Flow Map, mode delta |
|---|---|---|
| Couleur TPC = signe du vrai delta | 62,5 % | **66,2 %** |
| Signaux « TPC opposée à la bougie » | 91 alertes, 46 % justes | 34 alertes, **56 %** justes |
| Référence : couleur de la bougie elle-même | 64,9 % | |
| Référence : part des vraies divergences | 35 % | |

La TPC de l'original fait **moins bien que la simple couleur de la bougie**. Notre delta corps / range fait un peu mieux.

### Flow Map aligné (empreinte `da924c27ea99`)

Nouveau réglage **Mode TPC** : « VWAP (original) » par défaut, « Delta cumulé » en option. Mesuré sur le graphique, à côté de l'original :

| Unité | Couleur identique | Écart moyen de la clôture |
|---|---|---|
| 1 min | **300 / 300** | 0 |
| 5 min | **301 / 301** | 0,34 % du range |
| 15 min | 99,7 % | 0,43 % du range |

Les marqueurs de divergence dépendent seulement de la couleur. Ils sont donc identiques eux aussi.

## 5 quinquies. TMM1 : niveaux, flow score et SL triggers (28/11/2026)

**Méthode.** Les boîtes, labels et icônes de l'original ont été lus dans la page (`_graphics._primitivesCollection` : `dwgboxes`, `dwglabels`), puis un enregistreur a noté toutes les 5 s pendant environ 35 min les créations, changements et suppressions de zones. L'original calcule sur tout l'historique du serveur, pas seulement sur les bougies chargées : il affichait 18 niveaux entre 55 981 et 60 380, nés entre le 21 et le 28/11, pour un prix de 59 440. Chaque zone a été retrouvée dans 8 jours de bougies 1 min de Binance.

### Ce que fait l'original (mesuré)

| Élément | Constat |
|---|---|
| **Zone** | Le **range exact d'une seule bougie 1 min** : son plus haut et son plus bas, au centime près (18 zones sur 18). |
| **Bougie d'origine** | Petit corps (≤ 0,33 du range dans 17 cas sur 18) et longue mèche d'un côté (≥ 0,5 du range dans 17 cas sur 18). Ce n'est **ni** une bougie à gros volume (plusieurs sont sous la moyenne), **ni** un pivot régulier, **ni** une bougie dont le côté suit le vrai delta. |
| **Zone grise (« Forming Participants »)** | La zone naît grise à la clôture de sa bougie (vu en direct sur 16:21, 16:23, 16:25 et 16:33). Elle devient acheteuse si le prix s'en va par le haut, vendeuse par le bas, ou disparaît. Exemple : la zone grise de 16:23 est devenue acheteuse « 113 ◇ » à 16:29. |
| **Côté** | Décidé après coup, par le côté où le prix sort. Les niveaux survivants sont donc tous acheteurs sous le prix et vendeurs au-dessus. |
| **Flow score** | Zone de 16:23 : 10 × volume des bougies 16:24 à 16:28 / volume moyen des 20 bougies avant la naissance = **113,4, affiché 113**. Sur les niveaux anciens, cette formule ne retrouve pas les scores (288 affiché contre 218 à 297 selon la fenêtre). Partie **non décodée**. |
| **Fill count** | +1 à chaque retour du prix dans la zone après en être sorti (◆ 1 à 16:30, ◆ 2 à 16:34, ◆ 3 à 16:36). Une mèche qui traverse sans clôture au-delà ne supprime pas le niveau. |
| **Affichage** | Environ 9 niveaux par côté, les plus proches du prix. Au-delà, les zones existent toujours : elles clignotent quand une nouvelle zone apparaît. |
| **SL triggers** | 18 icônes sur l'historique chargé : ⛔ toujours sur une bougie haussière qui casse vers le haut, ✳️ toujours sur une bougie baissière qui casse vers le bas. Ce n'est **pas** le « balayage puis rejet » supposé au départ. |

### Règle reconstruite et validée par simulation

Simulation sur 8 jours de BTCUSDT 1 min, comparée aux 18 niveaux affichés par l'original à 16:22 :

1. Bougie avec corps ≤ 0,33 × range et plus longue mèche ≥ 0,5 × range : zone grise = son range.
2. Première clôture au-dessus : niveau acheteur ; en dessous : vendeur. Sans sortie dans les 3 bougies suivantes, la zone est supprimée. Une zone confirmée efface les zones grises qui la chevauchent.
3. Niveau supprimé à la clôture au-delà du bord opposé.

**Résultat : les 18 niveaux de l'original sont tous retrouvés, avec le bon côté.** La règle en produit 53 en tout : l'original a donc un filtre de plus, non trouvé. Les essais n'ont rien donné de mieux : chevauchement, volume, distance de sortie, suppression à la mèche, nombre de retests.

### Flow Map aligné (empreinte `25666e39ad2a`)

- Les niveaux suivent la règle ci-dessus. Le flow score suit la formule mesurée en direct. Les SL triggers sont les cassures de niveaux (⛔ / ✳ comme l'original). Les niveaux multi-unités sont désactivés par défaut.
- Paramètres retirés car inutiles : swing, confirmation par le flux, épaisseur de zone, score minimum, pivot et volume des SL triggers.
- **Vérifié sur le graphique** : 17 des 18 niveaux de l'original sont présents, avec le bon côté. Le 18e (vendeur 59 506,83) a été cassé depuis par le prix, l'original l'aurait donc supprimé aussi. Les flow scores des niveaux anciens restent différents (par exemple 13 contre 288).

### Limites

- Un seul score observé en direct. La règle de résolution vient d'abord de la simulation : l'observation en direct suggère un délai un peu plus long sur 2 des 4 zones grises.
- La comparaison en direct s'est arrêtée quand les originaux ont été retirés du graphique (vers 16:37).

## 6. Pour aller plus loin (et valider les hypothèses)

1. Comparaison côte à côte avec l'original : faite pour TMM2 (section 5 bis) et pour la TPC de TMM1 (section 5 quater). Niveaux, fill counts et SL triggers de TMM1 : section 5 quinquies. Reste à décoder le flow score des niveaux anciens et le filtre qui écarte une partie des zones.
2. ~~Lire la liste des paramètres de l'original~~ : fait (section 4 bis). Ils n'exposent aucun paramètre d'algorithme, donc le calibrage interne ne peut s'estimer que par comparaison visuelle.
3. **Backtest des signaux** : taux de réaction des zones intactes vs testées, des PA bleues vs vertes / rouges, des SL triggers. C'est la seule façon de savoir si le « flow score » apporte quelque chose.

*Usage éducatif. Pas un conseil financier.*
