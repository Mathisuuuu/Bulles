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
| **Niveaux acheteurs / vendeurs** | Où les gros intervenants placent leurs ordres, et leur force | **Mesuré sur l'original (section 5 quinquies)** : zone = range exact d'une bougie à petit corps et longue mèche. Elle devient acheteuse ou vendeuse selon le côté où le prix sort, et disparaît quand une clôture passe au-delà du bord opposé. Filtres décodés en section 5 sexies : confirmation en 4 bougies max, zone écartée si elle chevauche une zone plus ancienne du même côté sans la dépasser, 10 niveaux affichés par côté. |
| **Flow Score** | 1-9 faible, 10-99 normal, 100+ fort | `10 × volume entre la naissance et la confirmation ÷ volume moyen des 20 bougies précédentes`. Exact sur le cas observé en direct (113), faux sur les niveaux anciens : partie non décodée. |
| **Fill Count** | Nombre de fois testé, absent = intact | Nombre de **retours du prix** dans la zone (une entrée = +1), confirmé en direct. Clôture au-delà du bord opposé = zone supprimée. |
| **Niveaux gris** | Combat acheteurs / vendeurs, attendre la direction | **Mesuré** : toute nouvelle zone est grise (« en formation ») jusqu'à ce que le prix en sorte. Ce n'est pas une bougie à gros volume. |
| **Icônes** | ◇ intact 100+, ◆ testé 100+, ⧉ overlap intact, ▣ overlap testé (l'original affiche « ▣ 1 », pas « ■ ») | Reproduit tel quel. **Overlap** = un niveau du TF courant recouvre un niveau MTF actif du même côté. |
| **Priorité** | 1 : overlap intact ou 300+ intact ; 2 : 100+ intact ; 3 : 10-99 intact | Reproduit (taille du label + infobulle). |
| **Niveaux MTF** | Bord pointillé = début, plein = fin, label grisé = non respecté | Même détection sur 3m / 5m / 15m / 1H / 4H, sans repaint (`[1]` + `lookahead_on`), affichée en **colonne à droite** des prix comme sur les captures. Mesuré ensuite (section 5 undecies) : même règle de bougie que les zones du TF courant, niveau supprimé à la cassure (pas de grisé observé). |
| **Stop Loss Triggers** | Rouge au-dessus : vendeurs stoppés ; vert en dessous : acheteurs stoppés | **Mesuré** : ⛔ sur bougie haussière qui casse vers le haut, ✳️ sur bougie baissière qui casse vers le bas. Implémenté (section 5 septies) : nouveau plus haut / bas sur 20 bougies + bougie dans le sens + range ≥ 2 fois et volume ≥ 1,5 fois la moyenne des 20 bougies précédentes (21 icônes, 11 retrouvées sur 20). Règle exacte non trouvée. |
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
| **In-Depth / Simplified / Ultra** | Tous les niveaux / seulement max acheteurs-vendeurs + PA / max seulement | Reproduit. **Bulles (mesuré, section 5 sexies)** : une bulle sur chaque ligne dont le volume arrondi égale le max arrondi, aucune si ce max vaut 0 ; infobulle « Max Buyers: N ». |
| **Private Auctions** | « Cachées du carnet », puis respectées au retour ; vert / rouge / bleu (accord) ; estompée = touchée une fois ; disparaît = réconciliée | Sans accès au carnet, l'hypothèse la plus cohérente est : **niveaux sautés à l'intérieur de la bougie** (aucun ou presque aucun échange, d'où « invisibles » au passage : *single prints*, vides de liquidité). Le prix tend à revenir les combler. **Bleu** = les lignes juste au-dessus **et** juste en dessous du vide ont un delta dans le même sens (« les deux côtés sont d'accord »). Variante proposée : **imbalances empilées** du footprint. |
| **Live Transaction Flow** | Fond vert / rouge = qui mène ; police verte / rouge = divergence | **Mesuré (section 5 sexies)** : une ligne à **chaque mise à jour** temps réel (7 lignes) ; fond du prix = sens du prix depuis la ligne précédente (vert #1da05f, rouge #d40f0f, gris #5c5c5c). Colonne Flow **décodée (section 5 septies)** : 1000 × |achats − ventes| ÷ volume sur les 20 dernières mises à jour, tronqué ; achat si le prix monte depuis la mise à jour précédente, vente sinon ; vert si les achats mènent, rouge sinon. Police verte / rouge = divergence entre le sens du prix et celui du Flow. Modes « toutes les 10 s » et « transactions notables » conservés en option. |
| **TMA** | Mouvement le plus probable pour le range actuel ; SL ≥ 1× ; TP1/2/3 = 1/2/3× | **Mesuré : ATR(14) × 1, tronqué au tick** (écart max 0,01 avec l'original sur 58 relevés). Échelle SL / TP optionnelle. |
| **CS arrow** | Structure courte haussière / baissière | **Décodé (section 5 septies)** : « ┘ » vert quand une bougie clôture au-dessus du plus haut de la précédente, « ┐ » rouge quand elle clôture sous son plus bas ; sinon l'état ne change pas. |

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

**État de vérification (28/11/2026)** : les deux fichiers, dans leur version exacte (empreintes SHA-1 `77f02e0813e1` pour TMM1 et `ef6e10867e7b` pour TMM2, versions alignées après les parallèles des sections 5 bis à 5 duodecies), passent le compilateur Pine v6 de TradingView avec **0 erreur et 0 avertissement**. Contrôle du contrôle : une erreur volontaire ajoutée au code est bien signalée, puis disparaît une fois retirée.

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
| **Tableau : cadence** | Une ligne toutes les **10 s**, calée sur l'horloge (:00, :10, :20…). Prix = dernier prix. **Contredit par la mesure de la section 5 sexies** (une ligne à chaque mise à jour) | Constant sur 2 captures |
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

### SL triggers (empreinte `fcf239faf9fe`)

Comparaison avec les 18 icônes de l'original sur 9 h (541 bougies) :

| Règle testée | Icônes produites | Icônes de l'original retrouvées |
|---|---|---|
| Cassure d'un niveau à la clôture | 66 | 9 / 18 |
| Mèche au-delà du bord | 77 | 9 / 18 |
| Nouveau plus haut / bas sur 2 bougies + bougie dans le sens | 292 | 16 / 18 |
| Mèche à travers un niveau adverse + nouveau plus haut / bas sur 10 bougies + bougie dans le sens + volume ≥ moyenne 20 (**retenue**) | 29 | 10 / 18 |

Sur le graphique, la version retenue affiche 31 icônes sur la même fenêtre (contre 69 avant). Le nombre d'icônes est maintenant proche de l'original, mais seulement une sur deux tombe sur la même bougie : la vraie règle reste inconnue. Les deux réglages (période et volume) sont dans les paramètres.

### Limites

- Un seul score observé en direct. La règle de résolution vient d'abord de la simulation : l'observation en direct suggère un délai un peu plus long sur 2 des 4 zones grises.
- La comparaison en direct s'est arrêtée quand les originaux ont été retirés du graphique (vers 16:37).

## 5 sexies. Deuxième passe côte à côte : filtre des zones, Flow, bulles (28/11/2026, 17:20-17:50)

Originaux TMM1 et TMM2 remis sur le graphique à côté de Flow Map et Flow Feed. Données : primitives graphiques des quatre scripts, 21 jours de bougies 1 min et transactions agrégées Binance.

### TMM1 : quelles zones l'original garde

Les 20 niveaux de l'original correspondent chacun à une bougie 1 min réelle (plus haut et plus bas au centime). Leur bougie d'origine respecte la règle de la section 5 quinquies (corps ≤ 0,33, mèche ≥ 0,5). Notre simulation produisait 53 zones de trop. Quatre règles expliquent la différence :

| Règle | Preuve |
|---|---|
| **Confirmation en 4 bougies max** (et non 3) | Le niveau 59 409 de l'original a été confirmé à la 4e bougie |
| **Zone écartée si elle chevauche une zone plus ancienne du même côté sans la dépasser vers l'extérieur** (plus haut pour un vendeur, plus bas pour un acheteur) | Les zones qui dépassent sont gardées et marquées ⧉ (60 196 / 60 238, 59 855 / 59 881). Celles qui restent dedans ou dépassent vers le prix disparaissent (59 819, 59 857, 60 063, 60 074, 60 179, 60 282, 59 625, 59 065, 58 103) |
| **10 niveaux affichés par côté, les plus proches du prix** | L'original en montre exactement 10 + 10 ; les vendeurs de 61 000 à 64 000, valides par ailleurs, ne sont pas affichés |
| **Zones confirmées sur la même bougie traitées de la plus ancienne à la plus récente** | Sans cet ordre, deux zones imbriquées confirmées ensemble restaient affichées (59 600 / 59 602, 59 993 / 59 993,52) |

**Résultat sur le graphique** : Flow Map affiche 16 des 20 niveaux de l'original. Avant ces règles, il en affichait 13 sur 20, avec des zones tassées au-dessus du prix. Les 4 niveaux en trop (57 660, 58 372, 59 944, 59 600) n'ont pas d'explication commune : pas de chevauchement, et aucun seuil de volume, de corps, de mèche ou de délai qui les sépare des autres. Pistes testées sans succès : une seule zone en formation à la fois, un temps mort après une confirmation, une confirmation à 0,5 à 3 fois la hauteur de la zone.

**Affichage différé** : en direct, la zone grise de 17:27 (59 450-59 478) n'est devenue acheteuse qu'à 17:33. Le prix avait pourtant clôturé au-dessus dès 17:28, et son score (7) correspond à la formule calculée à 17:28. L'original calcule donc le score à la première clôture hors de la zone, mais ne change la couleur que plus tard, sans règle trouvée. Le score ne bouge pas quand le prix revient dans la zone (fill observé à 17:37, score inchangé).

**Flow score des anciens niveaux** : toujours non décodé. Les 19 scores relevés (de 2 à 309) ne s'expliquent par aucune des formules testées : volume de la bougie d'origine, volume traversé ensuite, ou « volume entre naissance et confirmation ÷ moyenne » avec d'autres fenêtres (au mieux 5 sur 19, le niveau du hasard). Le meilleur indice est le volume relatif de la bougie d'origine (corrélation de 0,66 sur les logarithmes).

### TMM2 : bulles, tableau, Private Auctions

| Élément | Mesure | Statut |
|---|---|---|
| **Bulles** | L'original affiche « Max Sellers: 17 » là où Flow Feed mesure 17,49 sur la même ligne, « 3 » pour 2,84 et « 1 » pour 0,80. Quand plusieurs lignes d'une bougie arrondissent au même max, chacune a sa bulle « 1 ». Aucune bulle quand le max arrondi vaut 0 (0,26 ou 0,39 par exemple) | **Décodé** : une bulle sur chaque ligne dont la valeur arrondie égale le max arrondi |
| **Aspect des bulles** | Texte « • » de taille large (de 1 à 5) ou huge (17), couleur #4caf50 / #f23645 à 50 % ; ligne de prix sur une seule bougie | Couleurs reprises ; seuil de taille décodé en section 5 decies |
| **Tableau : cadence** | Une ligne à chaque mise à jour temps réel, pas toutes les 10 s : la 2e ligne change toutes les 1 à 2 s (rythme de rafraîchissement de l'écran) | **Décodé** |
| **Tableau : couleurs** | Prix : #1da05f en hausse, #d40f0f en baisse, #5c5c5c inchangé. Fond du tableau #3a394e, texte #fafafa. Flow : dégradé de #6c867b vers #209e60 (vert) ou de #a16e6e vers #d30f0f (rouge) selon la valeur | **Décodé** ; Flow Feed affiche exactement les mêmes couleurs |
| **Flow** (décodé ensuite, section 5 septies) | Entier de 0 à 1000. Autour de 995 quand le marché est calme (une mise à jour par seconde), petit pendant les rafales (1, 9, 13, 21) ; deux lignes consécutives ont souvent la même valeur. Ne correspond ni au volume (une transaction de 4,7 BTC donne 231), ni à la part acheteurs / vendeurs sur 10, 30 ou 60 s, ni à celle de la bougie | **Non décodé.** Hypothèse retenue : délai en ms depuis la mise à jour précédente, plafonné à 1000 |
| **Couleur (vert / rouge) du Flow** | Vert ou rouge sans lien avec la couleur du prix (par exemple prix vert, Flow rouge) | Non décodé ; Flow Feed prend le delta live de la bougie |
| **Police** | Verte ou rouge sur quelques lignes de la colonne Flow seulement | Non décodé |
| **Private Auctions** | Zones = suites de lignes contiguës de la grille à 25 lignes, vertes ou rouges, opacité 0x33 ou 0x12, prolongées à droite | Forme mesurée, règle de sélection non trouvée |
| **CS** | Affiché « ┘ » en vert à la place d'une flèche | Une seule observation |

### Versions alignées

- **Flow Map** `59628ef69d1a` : confirmation en 4 bougies, règle de chevauchement, ordre de confirmation, 10 niveaux par côté. Compile sans erreur ; 16 niveaux sur 20 en commun avec l'original sur le graphique.
- **Flow Feed** `b57145d13b89` : une bulle par ligne à égalité avec le max, infobulle « Max Buyers: N », une ligne de tableau à chaque mise à jour avec les couleurs de l'original, Flow en ms (hypothèse). Compile sans erreur ; tableau vérifié en direct, mêmes couleurs que l'original.

## 5 septies. Troisième passe en direct : Flow, police, CS, Private Auctions (28/11/2026, 18:56-19:20)

Les deux originaux et nos deux scripts ont été redémarrés. Le tableau de l'original a été relevé à **chaque** mise à jour (abonnement à l'événement de mise à jour du script, environ 400 lignes), en même temps que la bougie en cours et les transactions agrégées Binance.

### Flow : décodé

| Élément | Règle | Preuve |
|---|---|---|
| **Valeur** | 1000 × \|achats − ventes\| ÷ (achats + ventes) sur les **20 dernières mises à jour**, **tronqué** | Après déploiement, en direct : **42 lignes sur 42 identiques** à l'original (avec l'arrondi au lieu de la troncature : écarts de 1) |
| **Achat ou vente** | Volume de la mise à jour compté en achat si le prix a monté depuis la mise à jour précédente, en vente sinon (**prix inchangé = vente**) | Les mises à jour à prix inchangé font toujours baisser un Flow vert et monter un Flow rouge |
| **Couleur** | Vert si les achats mènent, rouge sinon ; dégradé terne → vif selon la valeur | Les vraies parts acheteurs / vendeurs de Binance donnent le bon signe 94 fois sur 100 sur une fenêtre de 12 s, mais pas la bonne valeur : l'original utilise la règle du tick, pas le côté réel |
| **Police** | Verte quand le prix monte mais que le Flow baisse, rouge quand le prix baisse mais que le Flow monte, blanche sinon | En direct : 41 lignes sur 42 identiques |

Hypothèses écartées : délai entre deux mises à jour, millisecondes de l'heure (le Flow ne change pas quand le volume ne change pas), fenêtres de temps fixes (5 à 60 s), volume de la transaction.

### CS : décodé

« ┘ » vert (#1da05f) quand une bougie **clôture au-dessus du plus haut de la bougie précédente**, « ┐ » rouge (#d40f0f) quand elle **clôture sous son plus bas**. Sinon l'état ne change pas. La valeur reste fixe pendant la bougie en cours. Vérifié sur 18 bougies sur 18, puis en direct sur le graphique (même symbole, même couleur que l'original).

### Private Auctions : couleur trouvée, sélection non trouvée

Les zones n'apparaissent que sur les bougies vécues en direct depuis le chargement du script : elles sont construites à partir des mises à jour temps réel. Sur 6 bougies, les zones **sous la clôture sont vertes, celles au-dessus sont rouges** (6 sur 6). Elles couvrent surtout des lignes de la grille de 25 où il s'est peu échangé, et s'arrêtent aux lignes de gros volume. Mais certaines lignes sans volume ne sont pas marquées, et certaines lignes avec du volume le sont : aucun seuil testé (part du maximum, moyenne de la bougie, lignes sautées entre deux mises à jour) ne reproduit les 6 bougies. L'opacité (0x33 forte ou 0x12 faible) reste inexpliquée.

### SL triggers : nouvelle règle

Nouveau plus haut (ou plus bas) sur 20 bougies, bougie dans le sens, range ≥ 2 fois et volume ≥ 1,5 fois la moyenne des 20 bougies précédentes. Sur 10 h : 21 icônes, dont 11 des 20 icônes de l'original. La règle précédente (mèche à travers un niveau adverse) en donnait 31 pour 10 retrouvées.

### Versions déployées

- **Flow Map** `783ada8f2463` : nouvelle règle des SL triggers. Compile sans erreur ni avertissement.
- **Flow Feed** `773f7dddc558` : Flow, police de divergence et CS de l'original. Compile sans erreur ni avertissement. Tableau identique à l'original en direct (Flow, couleurs, police, CS, TMA).

## 5 octies. Quatrième passe en direct : Private Auctions et délai des zones grises (28/11/2026, 19:20-20:00)

### Méthode utilisée

1. **Relevé à chaque mise à jour.** Un abonnement à l'événement de mise à jour de chaque script (original et nôtre) enregistre, à chaque tick, ses boîtes, étiquettes et cellules de tableau, avec la bougie en cours. Cela marche même quand le graphique n'est pas visible, contrairement à un relevé par minuterie.
2. **Données de contrôle.** Transactions agrégées et bougies 1 min de Binance pour recouper volumes et prix.
3. **Hypothèses notées.** Chaque règle candidate est rejouée sur tous les états relevés (294 pour les Private Auctions) et notée par le nombre d'états reproduits à l'identique. On garde la meilleure, on regarde les échecs, on affine.
4. **Déploiement et comparaison en direct.** La règle retenue est codée, compilée (0 erreur), ajoutée au graphique à côté de l'original, puis les deux sont comparés en direct. En cas de doute, deux variantes tournent côte à côte (exemple ci-dessous pour le délai).

### Private Auctions : sélection trouvée (76 % des états)

| Élément | Règle |
|---|---|
| Grille | 25 lignes entre le plus bas et le plus haut de la bougie en cours |
| Volume par ligne | Volume de chaque mise à jour temps réel rangé dans la ligne de son prix (d'où des zones seulement sur les bougies vécues en direct) |
| Ligne forte | Au moins **60 %** du volume de la bougie (mesuré entre 56 et 62 %) |
| Zones | Suites de lignes non fortes ; **aucune zone** si la ligne forte est celle du plus bas ou du plus haut ; zone cachée si le prix est strictement dedans |
| Couleur | Verte sous le prix, rouge au-dessus (6 sur 6) |
| Opacité | En direct 0x19 ; après la clôture 0x33 si non touchée, 0x12 si touchée ; supprimée une fois traversée |

**223 états sur 294** reproduits à l'identique. Échecs restants : un gros ordre unique compte parfois comme ligne forte sous 60 %, et des zones bleues (« accord ») apparaissent parfois à la clôture, règle inconnue.

### Délai d'affichage des zones grises : trouvé

Une zone grise prend sa couleur (ou disparaît) à la **clôture de la bougie naissance + 5**, même si le prix est sorti de la zone dès la bougie suivante. Observé deux fois en direct (zone née à 18:33 colorée acheteuse, score 7, à 18:38 alors que la première clôture au-dessus était à 18:34 ; zone née à 18:22 effacée à 18:27), et cohérent avec un relevé plus ancien (17:27 → 17:33).

**Le délai ne concerne que l'affichage.** Deux variantes ont tourné côte à côte :

| Variante | Zones identiques à l'original |
|---|---|
| Logique entière retardée de 5 bougies (côté, chevauchements, suppressions) | 11 sur 20 |
| Logique dès la première clôture hors de la zone, sans délai d'affichage | 15 sur 20 |
| **Logique dès la première clôture, couleur affichée à naissance + 5 (retenue)** | **16 sur 20** |

Le côté et le flow score sont donc fixés à la première clôture hors de la zone ; seul le dessin reste gris jusqu'à naissance + 5. Réglage : « Bougies avant affichage de la couleur » (5 par défaut, 0 = pas de délai).

### Versions déployées

- **Flow Map** `10e7b5bece9c` : délai d'affichage des zones grises. Compile sans erreur ni avertissement.
- **Flow Feed** `fda347ef6b13` : détecteur « Mesuré (original, live) » des Private Auctions, par défaut. Compile sans erreur ni avertissement.

## 5 nonies. Cycle de vie des zones grises et flow score (28/11/2026, 20:00-21:10)

### Données

Entre 18:21 et 21:00, l'enregistreur a noté chaque naissance, coloration et suppression de zone de l'original : **23 cycles complets observés en direct**. Une simulation en JavaScript rejoue nos règles sur les bougies chargées et les note sur deux critères : les 23 cycles en direct, et les 11 zones de l'original situées dans la plage des bougies chargées.

### Règles trouvées

| Règle | Preuve |
|---|---|
| **Décision à la clôture de la bougie naissance + 5**, pas à la première clôture hors de la zone | Toutes les colorations et suppressions tombent à naissance + 5. La zone de 20:08 n'est sortie qu'à la 5e bougie et a quand même été colorée, ce qui exclut une limite de 4 bougies |
| **Côté = première clôture hors de la zone ; zone supprimée s'il n'y en a aucune, ou si une clôture passe ensuite de l'autre côté** | 18:22, 18:56, 19:12 et 20:50 sont sorties d'un côté puis ont clôturé de l'autre : toutes supprimées. 18:33 et 06:29 sont revenues dans la zone sans passer de l'autre côté : gardées |
| **Quand une zone prend sa couleur, toutes les zones encore grises sont effacées**, même sans chevauchement | Suppressions anticipées à 19:29, 20:07, 20:13 et 18:52, chaque fois à l'instant où une autre zone se colore |
| **Mèche minimale 0,48 du range** (et non 0,5) | La bougie de 20:37 (mèche à 0,4986) est une zone de l'original |
| Une bougie entièrement contenue dans une zone encore grise n'est pas une nouvelle zone (non implémenté) | 19:13, 19:54, 19:59 et 20:11 n'apparaissent jamais chez l'original |

| Logique | Cycles en direct reproduits | Zones de l'original retrouvées (plage chargée) |
|---|---|---|
| Avant (première clôture, 4 bougies max) | 12 sur 23 | 7 sur 11, 7 en trop |
| **Après (règles ci-dessus)** | **22 sur 23** | **10 sur 11, 3 en trop** |

**Sur le graphique, après déploiement** : Flow Map affiche les **17 zones** que montre l'original, avec le bon côté, et 4 de plus : 59 495 (18:40), 59 938 (05:02), et deux anciennes (57 363 et 58 372) nées avant les bougies chargées. Avant ces règles : 13 zones communes.

**Reste inexpliqué** :
- La zone de 18:40 a clôturé sous elle pendant 5 bougies sans jamais repasser au-dessus, pourtant l'original l'a supprimée à naissance + 5. La seule particularité trouvée : à la 5e bougie, une mèche est remontée exactement jusqu'au haut de la zone.
- Certaines bougies qui reviennent tester une zone déjà colorée ne deviennent pas des zones (19:10, 19:36, 19:48, 20:32), d'autres si (20:02, 20:17). Aucune règle simple ne sépare les deux groupes.

### Flow score : non décodé

Les 12 scores observés en direct (113, 7, 7, 31, 112, 3, 205, 3, 3, 32, 220, 6) sont fixés au moment de la coloration et ne bougent plus. La formule « 10 × volume de naissance + 1 à la première sortie ÷ moyenne des 20 bougies d'avant » en reproduit 4. Les gros scores (112, 205, 220) vont avec une bougie d'origine ou une bougie suivante de très gros volume, mais aucune des formules testées ne les reproduit :
- fenêtres de volume de −10 à +8 bougies, moyennes sur 5 à 100 bougies et décalées ;
- volume × corps, volume × range, delta par la couleur des bougies, normalisation par la hauteur de la zone ;
- volume échangé dans la zone, au-delà de la zone, à l'achat ou à la vente, d'après les ticks en direct et les bougies 1 s de Binance.

Le score utilise probablement des données que les bougies 1 min ne contiennent pas (sous-unité de temps ou ticks propres à l'original).

### Bougie contenue dans une zone grise (21:10-21:25)

Une bougie strictement contenue dans une zone encore grise (haut sous le haut de la zone, bas au-dessus de son bas) ne crée pas de zone. Cela explique 4 refus de l'original : 19:13, 19:54, 19:59 et 20:11. La bougie de 18:57, posée sur le bord de sa zone, apparaît bien, d'où l'inégalité stricte. Contrôle en direct après déploiement : la zone de 21:18 (59 299,7-59 303,5) est née, restée grise, puis a été supprimée à 21:24 (clôture au-dessus, puis en dessous), exactement comme chez l'original.

Sur les 37 bougies candidates relevées entre 18:22 et 21:18, l'original en refuse 10. Ces 4 refus sont expliqués. Il en reste 6 :
- **19:10, 19:48, 20:32** : très grandes bougies (range 1,8 à 5 fois l'ATR 14). **19:36 et 21:16** : range 1,3 et 1,45 fois l'ATR 14. **19:57** : non expliqué non plus.
- Un filtre « range maximal × ATR » a été testé (ATR 10, 14 et 20, moyenne simple ou RMA, seuils de 1,3 à 1,9) : il supprime les grandes bougies refusées, mais aussi une ancienne zone que l'original garde (60 052-60 082). **Non retenu.**

### SL triggers : règle exacte toujours non trouvée

Les 20 icônes de l'original (10:49 à 20:52) ont été testées contre plusieurs familles de règles :

| Règle testée | Icônes retrouvées | Icônes émises |
|---|---|---|
| Règle actuelle de Flow Map | 11 sur 20 | 21 |
| Cassure d'un pivot (gauche 15, droite 8) par la mèche | 10 sur 20 | 19 |
| Cassure d'une zone par la clôture | 8 sur 20 | 31 |
| Cassure d'une zone par la mèche | 10 sur 20 | 55 |
| Nouveau plus haut ou plus bas sur N bougies (N de 3 à 30, mèche ou clôture, filtre de corps) | 9 à 14 sur 20 | 40 à 87 |

Aucune ne fait mieux que la règle actuelle. Certaines icônes tombent sur des bougies de très faible volume et de très petit range (20:52 : 8 points, 2 BTC), ce qui laisse penser que l'original se déclenche sur les ticks à l'intérieur de la bougie, pas sur ses OHLC.

### Version déployée

- **Flow Map** `7685b9972610` : décision à naissance + 5, suppression en cas de clôture de l'autre côté, effacement des zones grises à chaque coloration, mèche minimale 0,48, pas de zone pour une bougie strictement contenue dans une zone grise. Compile sans erreur ni avertissement.
- **Comparaison sur le graphique à 21:24** : toutes les zones de l'original de la période chargée sont présentes chez Flow Map, avec le bon côté. Flow Map en a 2 de plus : 59 495 (18:40, déjà connue) et 59 299-59 313 (21:16, bougie refusée par l'original, voir ci-dessus). Les 8 zones « 4d » de l'original démarrant à 14:30 sont ses anciens niveaux projetés, nés avant les bougies chargées.

## 5 decies. Icônes, ancrage des zones et taille des bulles (28/11/2026, 21:25-21:40)

### Icônes des zones : un écart corrigé

Le guide décrivait déjà les icônes (◇ intacte avec score ≥ 100, ◆ testée, ⧉ chevauchement intact). Le relevé de toutes les étiquettes de l'original depuis 18:21 confirme ce fonctionnement et corrige deux détails :
- **◇ devient « ◆ 1 »** au premier retour du prix (19:31 : « 205 ◇ » à 19:37, « ◆ 1 » à 19:48 ; « ◆ 2 » à 20:22). Le score reste affiché.
- **Zone en chevauchement** (20:17, posée sur la zone vendeuse de 20:08) : « ⧉ » à la coloration, puis **« ▣ 1 »** au premier retour, et **le score (32) reste affiché**. Flow Map affichait « ■ » et masquait le score : corrigé.
- Les étiquettes de l'original n'ont pas d'infobulle.

### Bord gauche des zones : non décodé

Chez l'original, une zone colorée ne commence pas à sa bougie de naissance mais plus tôt, à une distance variable : 19:31 → 19:11, 20:08 → 19:32, 20:17 → 19:55, 20:24 → 19:36, 20:37 → 19:16, 18:33 → 18:03, 18:47 → 17:42, 19:02 → 17:25, 21:11 → 20:29. Les zones de 19:24 et 20:02 partent toutes les deux de 17:59 : la seconde a remplacé la première, cassée à 20:04, et a repris son bord gauche.

Hypothèses écartées pour ce bord gauche :
- distance fixe ;
- bougie de plus gros volume ;
- dernière bougie qui touche la zone ;
- dernière bougie passée sous la zone.

Plusieurs de ces bougies ferment sur leur extrême (clôture = plus haut ou plus bas), mais cela ne suffit pas à les désigner. Ce bord n'est qu'un choix d'affichage et ne change pas la logique des zones.

Le score ne s'explique pas non plus par ce bord gauche. Les mesures suivantes ont été testées :
- volume échangé dans la zone entre ce bord et la naissance, d'après les ticks ;
- achats et ventes séparés, sur la bougie et sur les 5 suivantes ;
- volume par point de hauteur de zone.

Aucune ne suit les scores. Par exemple, la zone de 20:08 a 69 BTC échangés dans sa bande pour un score de 3.

### Taille des bulles TMM2 : décodée

Sur les 145 bulles de l'original visibles à 21:30 :
- 142 sont « large », avec des valeurs arrondies de 1 à 9 ;
- 3 sont « huge », avec 12, 17 et 52.

Les rapports au volume moyen (20 ou 50 bougies, valeur ou bougie entière) se chevauchent entre les deux groupes. La valeur absolue, elle, les sépare nettement. **Règle retenue : « huge » si la valeur arrondie atteint 10.** Flow Feed utilisait un seuil relatif (2,5 fois une moyenne glissante) : remplacé.

### Versions déployées

- **Flow Map** `9d535fff1158` : icône ▣ et score affiché pour les zones en chevauchement. Compile sans erreur.
- **Flow Feed** `a4162742dcca` : taille des bulles par seuil absolu de 10. Compile sans erreur ; script enregistré et mis à jour sur le graphique. Les bulles sont tracées à partir des ticks en direct : elles réapparaissent bougie après bougie après la mise à jour.

## 5 undecies. Niveaux multi-timeframe de l'original (28/11/2026, 21:40-22:05)

Les niveaux MTF de l'original n'avaient jamais été comparés : ils sont désactivés dans ses réglages. J'ai activé temporairement ses niveaux 5m et 15m, je les ai relevés, puis j'ai remis ses réglages d'origine (vérifiés identiques après coup).

**Incident de méthode.** Un premier essai par l'API de la page (`setInputValues` avec la liste complète des réglages) a mis l'original en erreur « Can't parse pine », sans retour possible. Je l'ai retiré puis rajouté depuis « Invite-only » (nouvel identifiant UQhL8d, réglages identiques). Le même appel casse aussi notre Flow Map. **À retenir** : ne modifier que les réglages voulus (liste partielle) pour nos scripts, et passer par la fenêtre de réglages pour l'original.

### Ce que montre l'original

Il affiche 6 niveaux MTF à 21:48. Leur étiquette a la forme « ▼ 5M | 7 » (flèche, unité de temps, score).

| Niveau | Bornes | Origine trouvée |
|---|---|---|
| ▼ 15M, score 5 | 59 275,15 - 59 347,71 | bougie 15m de 20:15 (corps 0,20, mèche 0,51) |
| ▼ 15M, score 5 | 59 472,58 - 59 512,01 | bougie 15m de 18:45 (0,25 / 0,71) |
| ▼ 5M, score 7 | 59 299,59 - 59 339,89 | bougie 5m de 20:25 (0,29 / 0,69) |
| ▼ 5M, score 8 | 59 430,29 - 59 529,22 | bougie 5m de 17:25 (0,17 / 0,78) |
| ▲ 5M, score 33 et 7 | 58 812,81 - 59 248,92 ; 58 000 - 58 350 | antérieures aux bougies 1 min chargées |

**Décodé : un niveau MTF est la même règle que les zones du TF courant, appliquée aux bougies 5m ou 15m.** Le niveau a le range exact d'une bougie à petit corps (≤ 0,33) et longue mèche (≥ 0,48). Les 4 niveaux nés dans les bougies chargées correspondent tous à une telle bougie.

**Observé aussi :**
- Les niveaux cassés disparaissent. Les acheteurs 15m de 14:30, 14:45 et 15:30, cassés par une clôture avant le relevé, ne sont plus là. Flow Map les affichait en grisé : ils sont maintenant supprimés.
- Un niveau contenu dans un niveau plus ancien du même côté n'apparaît pas. Les acheteurs 15m de 13:45 et 5m de 13:55 sont dans l'ancien niveau 58 812-59 248 : même règle de dominance que les zones 1 min.

**Non décodé : l'ordre entre niveaux qui se chevauchent.** Huit variantes ont été simulées : décision sur 5 bougies du TF supérieur ou sur 5 bougies 1 min, avec ou sans effacement des gris, avec ou sans dominance. Aucune ne retrouve les 4 niveaux à la fois :
- en 15m, l'original garde 20:15 et pas 19:15 ni 20:00, nés plus tôt sur les mêmes prix ;
- en 5m, il garde 20:25 et pas 20:15, mais garde 17:25 et pas 17:30.

La meilleure variante, déployée, retrouve 15m 18:45 et 5m 17:25.

Le score MTF n'est pas décodé non plus. Flow Map calcule 10 × volume de la bougie ÷ moyenne.

### Version déployée

- **Flow Map** `529c91eb89e3`, instance bpH1PW (l'ancienne DLNBN5 a été retirée). Changements :
  - niveaux MTF par la règle de bougie, décidés 5 bougies du TF supérieur plus tard ;
  - suppression à la cassure par une clôture ;
  - dominance par un niveau plus ancien du même côté ;
  - suppression des réglages devenus inutiles : profil de marché et longueur de swing.
- Compile sans erreur et calcule sur le graphique. Les MTF de Flow Map sont remis à leur valeur par défaut (désactivés), comme ceux de l'original.

## 5 duodecies. Zones bleues des Private Auctions de TMM2 (28/11/2026, 22:05-22:30)

### Lecture des couleurs

Les couleurs lues dans les primitives de la page sont stockées octets inversés (AABBGGRR) :

| Valeur lue | Couleur réelle |
|---|---|
| `4536f2` | rouge #f23645 (vendeurs) |
| `50af4c` | vert #4caf50 (acheteurs) |
| `ff0000` | **bleu** #0000ff (« accord ») |

Une première lecture avait pris le rouge pour du bleu. Elle est corrigée ici.

### Ce qui est établi

Les observations portent sur 131 bougies avec zones PA, dont 31 bleues, enregistrées en continu de 18:21 à 22:00.

- **Apparition :** une zone bleue apparaît à la clôture de la bougie. Elle reste en place jusqu'à ce que le prix la traverse.
- **Alpha :** le bleu a un alpha de 26. Le vert et le rouge passent à 33 tant qu'ils ne sont pas touchés, puis à 12 une fois touchés.
- **Exclusivité :** une bougie bleue n'a **jamais** de zone verte ou rouge (0 cas sur 31). Le bleu remplace donc le côté de la bougie : ce n'est pas une zone de plus.
- **Bougies vertes et rouges à la fois :** 18 bougies ont une zone verte et une zone rouge en même temps. Le bleu n'est donc pas « acheteurs et vendeurs présents ensemble ».

### Hypothèses rejetées

Aucune de ces mesures ne sépare les bougies bleues des autres (les quartiles se recouvrent) :

- sens et corps de la bougie ;
- clôture contre la clôture précédente ;
- delta acheteurs / vendeurs de la bougie (médiane 0 dans les deux groupes) ;
- nombre de ticks et volume ;
- clôture sur un extrême, bougie inside ou outside ;
- ligne de séparation sous 60 % : 19:31 (82 %) et 20:09 (80 %) sont bleues ; 18:23 (65 %) est verte.

Le delta ligne par ligne n'aide pas non plus : l'écart entre la ligne maximale des acheteurs et celle des vendeurs fait moins bien que « jamais bleu ».

### Règle trouvée : les zones déjà présentes (22:15-22:35)

La couleur dépend des **zones PA encore actives** que la bougie touche, pas de la bougie seule :

| Classe de la bougie | Touche une zone rouge active | Touche une zone verte active |
|---|---|---|
| Verte | 37 / 39 | 26 / 39 |
| Rouge | 16 / 31 | 25 / 31 |
| Bleue | **7 / 28** | 14 / 28 |

Croisé avec le sens de la bougie, sur 114 bougies :

| Haussière ? | Touche vert | Touche rouge | Bleues / autres |
|---|---|---|---|
| oui | non | non | **8 / 1** |
| oui | oui | non | **7 / 2** |
| oui | non | oui | 1 / 14 |
| oui | oui | oui | 2 / 25 |
| non | (tous les cas) | | 10 / 44 |

Règle retenue : **une bougie haussière qui ne touche aucune zone vendeuse active donne des zones bleues** (15 bonnes prédictions, 3 fausses alertes, 13 bleues manquées). Elle classe juste 86 % des bougies, contre 75 % si on ne met jamais de bleu.

Le pendant baissier (bougie baissière qui ne touche aucune zone acheteuse) ne fonctionne pas aussi bien : 5 bleues contre 7 autres. Il n'est pas retenu.

Les 13 bleues manquées sont surtout des bougies baissières, réparties sans motif visible. C'est la part encore non décodée.

### Version déployée

- **Flow Feed `4add490a5408`**, instance BATLqy (mise à jour et enregistrée) :
  - en mode mesuré, à la clôture, la bougie reçoit des zones bleues si elle est haussière et ne touche aucune zone rouge active ;
  - couleur « accord » par défaut passée à #0000ff, celle de l'original.

## Journal de la session autonome (28/11 23:30 - 29/11 09:30)

- **23:35, contrôle avec plus de données (142 bougies, 32 bleues).** La règle haussière tient : 16 bleues sur 21 prédites, 20 bleues haussières au total. Bougies baissières (12 bleues sur 66) : rien ne les sépare pour l'instant. Testés : zones touchées (verte, rouge, bleue), nombre de zones actives de chaque côté, position des zones par rapport à la clôture, position de la clôture dans la bougie. Échec, piste suivante : l'historique des 2-3 bougies précédentes.
- **23:35-00:05, flow score et bord gauche (TMM1).**
  - **Enregistreur TMM1 relancé :** l'ancien s'était arrêté avec la suppression de 4BIS0X. Le nouveau suit `__EV.UQhL8d` et relève une copie à chaque changement des objets dessinés.
  - **Calcul sur l'historique :** l'original, rajouté, a recalculé ses scores sur les données passées. Le score de 18:25 reste 112, comme en direct. Le score n'utilise donc que des données reproductibles.
  - **Zones = range complet de la bougie naissance :** vérifié sur 8 cas (haut et bas exacts). C'est déjà ce que fait Flow Map.
  - **Bord gauche :** tant qu'elle est grise, la zone part d'une ancre fixe (15:30). À la coloration (naissance + 5), le bord gauche saute sur une bougie plus ancienne : 20:02 → 18:25, 23:12 → 21:45, 05:57 → 05:36. Aucune règle simple ne retrouve cette bougie : dernière bougie qui contient la zone, clôture ou mèche au-delà, corps qui contient la zone (testées).
  - **Indice pour le score :** le 471 de la zone de 23:12 correspond à 10 × volume de la bougie de cassure 23:13 (108 BTC) ÷ moyenne des 20 bougies avant le bord gauche (473). Mais une recherche exhaustive (somme ou maximum des volumes de naissance + a à naissance + b, moyenne sur 3 à 120 bougies ancrée à la naissance, au bord gauche ou plus tard) ne retrouve pas les trois scores connus (7, 112, 471) à la fois. **Non décodé.** Les nouvelles zones de la nuit seront enregistrées avec leur score dès leur coloration.
- **00:05-00:20, flow score avec 7 zones connues** (4 nouvelles, enregistrées à la coloration) :

  | Naissance | Bord gauche | Côté | Score | Volumes des bougies naissance à +5 (BTC) |
  |---|---|---|---|---|
  | 05:57 | 05:36 | vendeur | 7 | 1,2 · 2,5 · 1,4 · 3,8 · 2,4 · 2,1 |
  | 20:02 | 18:25 | vendeur | 112 | 1,9 · 1,3 · 1,1 · 2,9 · 11,7 · 6,8 |
  | 23:12 | 21:45 | acheteur | 471 | 1,0 · **108,4** · 19,5 · 3,4 · 2,7 · 0,9 |
  | 23:34 | 20:08 | vendeur | 3 | 5,4 · 1,5 · 0,8 · 3,4 · 3,4 · 1,5 |
  | 23:40 | 23:02 | vendeur | 92 | 2,1 · 1,9 · **30,8** · **53,3** · 2,8 · 1,2 |
  | 23:47 | 23:19 | acheteur | 34 | 0,2 · 0,8 · **22,4** · **27,2** · 0,5 · 0,7 |
  | 23:53 | 23:30 | acheteur | 2 | 1,5 · 1,7 · 1,7 · 2,3 · 0,8 · 1,4 |

  Les gros scores viennent toujours avec de gros volumes dans les 5 bougies après la naissance. Le score est donc bien un volume relatif mesuré entre la naissance et la coloration. Mais aucun dénominateur ne retrouve les 7 valeurs à la fois. Testés : moyenne sur 20 bougies à la naissance ou au bord gauche, volume des seules bougies qui clôturent au-delà de la zone, et, sur les ticks en direct, volume et delta dans la zone ou au-delà. Le delta au-delà de la zone retrouve 3 scores sur 5 (3, 34, puis 471 à un facteur 2 près, car l'enregistreur de ticks manque une partie du volume). Piste à suivre avec plus de zones.
- **00:30-00:55, SL triggers : nouvelle règle déployée.**
  - **Données :** l'original n'affiche que ses 20 dernières icônes. Avec le relevé précédent, cela donne une plage continue de **29 icônes** (08:23-23:32).
  - **Ce qui distingue les icônes :** le volume avant tout (volume ÷ moyenne des 100 bougies : médiane 2,1 sur les icônes, contre 0,46 sur les autres bougies), puis un gros corps (médiane 0,74 du range).
  - **Recherche sur une grille de paramètres :** période de cassure 3 à 240 bougies, moyenne de volume sur 10 à 200, seuil de volume 0 à 4, corps minimal 0 à 0,6, sens de la bougie imposé ou non.
  - **Meilleure règle :** nouveau plus haut (ou plus bas) sur 30 bougies, clôture dans le sens, corps ≥ 60 % du range, volume ≥ 2 × la moyenne des 100 bougies précédentes. **13 icônes retrouvées sur 29, 4 fausses alertes.** L'ancienne règle de Flow Map, sur les mêmes 29 : 13 retrouvées, 14 fausses alertes.
  - **Attention au surapprentissage :** la règle a été choisie sur ces mêmes données.
  - **Déploiement :**
    - Flow Map `6c4bf3f45ff6` est enregistré (non publié) sous « Flow Map [RE] », instance miQ3dl. L'ancienne instance bpH1PW, dont le script n'était pas enregistré, est retirée.
    - Le réglage « Range min » est remplacé par « Corps min (part du range) ».
  - 16 icônes sur 29 restent non reproduites. Plusieurs tombent sur des bougies de petit volume, ce qui confirme l'idée d'un déclenchement intrabar.
- **01:00-01:15, flow score avec 10 zones connues.**
  - **Nouvelles zones :** 00:08 (vendeur, **510**), 00:37 (vendeur, **1 169**), 00:44 (vendeur, **58**).
  - **Volumes des bougies naissance à +5 :**
    - 00:08 : 2,4 · 43,3 · 1,9 · 1,1 · 3,0 · 164,6 ;
    - 00:37 : 0,9 · 2,8 · 23,3 · 69,7 · 30,6 · 0,2 ;
    - 00:44 : 35,4 · 34,9 · 0,6 · 0,3 · 0,2 · 1,8.
  - **Ticks complets :** le volume cumulé des ticks enregistrés égale le volume des bougies (couverture 100 % sur les 8 zones récentes), donc les tests au niveau du tick sont fiables.
  - **Recherche exhaustive :**
    - numérateur : volume ou delta dans la zone, au-delà de la zone, du côté opposé, ou total ;
    - fenêtres : naissance + 0 à 2 jusqu'à + 1 à 6 ;
    - dénominateur : moyenne des volumes sur 5 à 100 bougies.
  - **Résultat :** au mieux 3 scores sur 8, le niveau du hasard. Le rapport entre le score et le volume relatif des 5 bougies suivantes varie de 0,4 à 1,6. **Non décodé.** Il faut sans doute un autre ingrédient : chevauchement avec d'autres zones (510 et 1 169 sont des zones qui en chevauchent d'autres), ou une pondération par la distance au prix.
- **01:27-01:35, zones bleues des PA (207 bougies, 43 bleues).**
  - **Règle haussière :** elle tient (20 bleues sur 29 prédites). Elle classe juste 85 % des bougies, contre 79 % si on ne met jamais de bleu.
  - **Bougies baissières : 15 bleues sur 101.** Testés, sans séparation exploitable :
    - sens des 1 et 2 bougies précédentes ;
    - classe PA de la bougie précédente ;
    - plus haut / plus bas au-delà de la bougie précédente ;
    - clôture par rapport à la clôture précédente ;
    - zones touchées ;
    - volume relatif aux 2 bougies précédentes.
  - **Cas les plus marqués, trop rares pour une règle :** pas de zone verte touchée (6 bleues sur 15), volume faible (6 sur 16). Prédire bleu dans ces cas ferait plus d'erreurs que de bonnes réponses. **Non retenu.**
- **01:53-02:10, exceptions du modèle PA pendant la bougie (2 063 états).**
  - **Résultat global :** le modèle (grille de 25 lignes, ligne forte ≥ 60 %) reproduit **59,5 %** des états, contre 76 % sur les 294 premiers.
  - **Répartition des 836 échecs :**
    - 371 fois, le modèle n'affiche rien alors que l'original a une zone ;
    - 226 fois, c'est l'inverse ;
    - 183 fois, le nombre de zones diffère ;
    - 56 fois, ce sont les bords qui diffèrent.
  - **Hypothèses écartées :**
    - **Décalage d'horloge :** décaler l'heure des relevés de −20 s à +2 s ne change rien (59 % à 60 %).
    - **Seuil de ligne forte :** les lignes où l'original coupe une zone ont parfois 0 % du volume dans notre découpage. Ce n'est donc pas une question de seuil.
  - **Cause trouvée : la finesse des données, pas une règle.**
    - Le taux de réussite baisse heure par heure : 77 % à 19 h, 65 % à 20 h, 56 % à 22 h, 41 % à 0 h.
    - Dans le même temps, le volume reste couvert à 100 %, mais le nombre de mises à jour de prix par minute passe de 64 à 43.
    - Chaque mise à jour regroupe alors plus de transactions sous un seul prix, ce qui fausse leur répartition dans les 25 lignes.
    - L'original voit probablement chaque transaction. Flow Feed, qui lit les mêmes mises à jour groupées, ne pourra pas faire mieux par une règle. **Limite de données, non corrigeable dans le script.**
- **02:20-02:45, bord gauche des zones colorées de TMM1 (33 couples naissance → bord gauche).**
  - **Meilleure règle :** « dernière bougie antérieure du même sens que la zone (baissière pour vendeur, haussière pour acheteur) qui contient entièrement la zone » : **11 sur 33 exacts**. Tous les ratés tombent sur une bougie plus récente que celle de l'original.
  - **Filtres ajoutés sur cette bougie** (volume, range, corps au-dessus d'un seuil) : 12 sur 33 au mieux.
  - **Piste « ouverture sans mèche » :** 70 % des bougies de bord gauche ouvrent exactement sur leur plus haut ou plus bas, contre 59 % de toutes les bougies. Les règles bâties dessus font 0 à 9 sur 33. **Écartée.**
  - **Observations :** certains bords gauches ne contiennent pas la zone ou sont de sens opposé (18:59 pour les zones vendeuses de 20:24 et 21:02). Des bougies plus récentes à fort volume sont sautées (20:48, 57 BTC, pour 21:08 vendeur). Le bord dépend donc probablement du même calcul caché que le flow score. **Non décodé, Flow Map inchangé.**
- **02:48-03:15, règle des SL triggers (29 icônes de TMM1, 14:16-02:45).**
  - **Constat :** toutes les icônes ✳️ (sous la bougie) sont sur des bougies baissières, toutes les ⛔ (au-dessus) sur des bougies haussières.
  - **Recherche en grille** (3 360 combinaisons) : nouveau extrême sur N bougies, corps minimum, volume face à une moyenne de 5 à 100 bougies, range face à la moyenne des 20.
  - **Règle retenue :** nouveau plus haut / bas sur 30 bougies, corps ≥ 60 % du range, volume ≥ 1,2× la moyenne des **10** bougies précédentes, range ≥ la moyenne des 20. **17 icônes retrouvées sur 29, 8 fausses alertes.** La règle précédente (volume ≥ 2× la moyenne des 100) ne faisait plus que 10 sur 29 avec 2 fausses alertes sur ces données, car le volume de la nuit est faible face à la moyenne des 100.
  - **Contrôle de surapprentissage :** sur la première moitié des icônes, 8 sur 15 et 6 fausses alertes ; sur la seconde, 9 sur 14 et 2 fausses alertes. L'ancienne règle faisait 8 sur 15 puis 2 sur 14. Le seuil de volume optimal change d'une moitié à l'autre : c'est la partie la moins sûre.
  - **Ratés restants :** surtout des icônes en grappe (14:38-14:40, 21:49-21:52), posées sur des bougies qui prolongent une cassure sans faire de nouvel extrême sur 30. Une règle « prolongement de la bougie précédente » en retrouve 4 de plus mais double les fausses alertes. **Non retenue.**
  - **Déployé :** Flow Map `f21eb7636aef` (0 erreur, 0 avertissement), enregistré sous « Flow Map [RE] ». Sur le graphique, il affiche exactement 17 icônes justes et 8 fausses, comme la simulation.
- **03:18-03:45, flow score des zones de TMM1 (14 zones, scores 2 à 1169).**
  - **Lecture des labels :** le score est un label placé à droite (x vide), à la hauteur du **milieu** de la zone. Les zones grises ont un label vide. Une fois posé, le score ne change plus ; seuls les compteurs de fills évoluent.
  - **Jeu de données :** 14 zones dont on connaît la bougie de naissance (range exact d'une bougie) et le score, soit 4 de plus qu'au cycle précédent.
  - **Corrélation de rang avec le score :** volume des 5 bougies après la naissance ÷ moyenne des 20 bougies avant : **0,96**. Le volume de la bougie de naissance, le volume vu entre le bord gauche et la naissance, ou le mouvement du prix : bien moins.
  - **Formule ajustée :** score ≈ 2 × (V5 ÷ moyenne 20)^1,5. Elle explique 95 % de la variance du log du score. En validation croisée (une zone retirée à chaque fois), l'exposant reste entre 1,50 et 1,56 et l'erreur hors échantillon est ×1,46.
  - **Comparaison (erreur moyenne en facteur) :** ancienne formule de Flow Map (10 × volume jusqu'à la première sortie ÷ moyenne) ×4,5 ; linéaire sur 5 bougies ×2,3 ; nouvelle **×1,4**. Exemples : 1169 → 1315, 471 → 397, 112 → 81, 92 → 76, 2 → 2.
  - **Pas exact :** l'écart restant (58 → 22, 24 → 14) vient probablement d'un volume au tick (acheteurs / vendeurs) que la bougie 1 min ne donne pas. Le seuil ◇ (≥ 100) n'est donc pas toujours respecté (112 → 81).
  - **Déployé :** Flow Map `069806b67a84` (0 erreur, 0 avertissement), enregistré. Sur le graphique, les zones communes aux deux scripts donnent 2 / 2, 6 / 9, 7 / 14, 7 / 16, 69 / 56, 112 / 81, 131 / 91 (original / Flow Map), dont plusieurs hors du jeu d'ajustement. Le score MTF n'est pas modifié.
- **03:48-04:10, bord gauche des zones colorées, deuxième essai (33 couples).**
  - **Constat :** 24 bougies de bord gauche sur 33 contiennent entièrement la zone, et 27 la touchent. Une seule est la bougie de naissance d'une autre zone : le bord n'est pas ancré sur une zone plus ancienne.
  - **Hypothèses testées, toutes en échec :**
    - dernier passage du prix au-delà du bord extérieur, dernière clôture au-delà ou dedans, début de la dernière série de bougies qui touchent la zone : 0 à 3 sur 33 ;
    - pivot sur 3 bougies qui touche la zone : 1 sur 33 ;
    - cumul en arrière du volume échangé dans la zone jusqu'à un seuil (volume des 5 bougies du score, de la bougie de naissance ou moyenne des 20, ×0,25 à ×20) : 4 sur 33 au mieux ;
    - dernière bougie contenant le haut, le bas ou le milieu de la zone, avec ou sans début de série : 7 sur 33 ;
    - première bougie contenant la zone après la N-ième clôture au-delà du bord extérieur : 8 sur 33.
  - **Conclusion :** aucune règle ne bat « dernière bougie du même sens qui contient la zone » (11 sur 33). Le bord gauche ne change que l'affichage, pas les signaux ni les scores. **Non décodé, abandonné pour cette session.**
- **04:15-04:45, bougies candidates refusées par TMM1 (51 candidates, 23:34-04:15).**
  - **Méthode :** toutes les bougies à petit corps (≤ 0,33) et longue mèche (≥ 0,48) depuis 23:34, comparées aux naissances relevées chez l'original (une boîte au range exact de la bougie). 38 sont devenues des zones, 13 ont été refusées ; 1 zone (00:50) est née hors de notre règle.
  - **Comparaison acceptées / refusées :**
    - 7 refusées sur 13 chevauchent une zone colorée, contre 4 acceptées sur 38 ;
    - 4 refusées sur 13 naissent sur la bougie où une autre zone prend sa couleur, contre 0 acceptée.
  - **Règle trouvée :** pas de zone pour une bougie **entièrement contenue dans une zone colorée** (bords compris), ni sur la bougie où **une autre zone prend sa couleur**. Un simple chevauchement ne suffit pas : 02:49 et 03:02, en partie sur une zone vendeuse, sont acceptées. Elle s'ajoute à la règle déjà connue des zones grises (bougie strictement contenue).
  - **Score :** 10 refus sur 13 reproduits (2 seulement avec la règle grise seule), et **aucune** des 38 zones acceptées refusée à tort. Les bougies candidates sont donc bien classées à 49 sur 51 (96 %), contre 40 sur 51 avant. Restent 00:24, 01:17 et 03:45, sans cause visible.
  - **Déployé :** Flow Map `281394c0323a` (0 erreur, 0 avertissement), enregistré.
  - **Contrôle sur le graphique :** 13 zones communes sur 20 et 21. Les écarts récents viennent de décisions de couleur en amont, pas de la nouvelle règle. Exemple : la zone de 00:02 est restée grise puis a disparu chez l'original, alors que Flow Map l'a colorée ; elle bloque ensuite la zone de 00:37. **Piste suivante :** les zones grises qui disparaissent sans prendre de couleur.
- **04:44-05:05, sort des zones grises (41 zones nées depuis 23:34).**
  - **Mesure :** pour chaque zone, moment de la prise de couleur ou de la disparition, en minutes après la clôture de naissance.
    - Les zones colorées prennent leur couleur à **5,0** (fin de la 5e bougie), parfois à 4,8, donc pendant la 5e bougie.
    - Les zones effacées par la prise de couleur d'une autre zone disparaissent entre 0 et 3 minutes.
    - Les autres zones supprimées disparaissent à **4,0**, à la fin de la 4e bougie, donc une bougie **avant** la décision de couleur.
  - **Modèle actuel de Flow Map** (côté = première clôture hors de la zone, suppression sans sortie ou si une clôture repasse de l'autre côté, effacement des grises quand une autre zone se colore) : **37 sorts sur 41 reproduits (90 %)**.
  - **4 écarts**, tous des zones supprimées à 4,0 par l'original alors que Flow Map les colore : 00:02 (vendeuse), 03:20, 03:48 et 04:11 (acheteuses).
    - Aucune ne chevauche de zone colorée (vérifié sur l'instantané juste avant, l'enregistreur ne gardant que les changements).
    - Ni le score, ni le range, ni le sens de la bougie de naissance, ni la position de la dernière clôture ne les distinguent des zones colorées.
    - Aucune naissance de zone particulière sur la 4e bougie.
  - **Non décodé, Flow Map inchangé.** Piste : une condition évaluée à la fin de la 4e bougie (peut-être sur le flux d'ordres, que la bougie 1 min ne montre pas).
- **05:11-05:40, zones bleues des PA de TMM2, nouvelle règle (358 bougies, 19:00-05:10).**
  - **Contrôle hors échantillon de l'ancienne règle** (bougie haussière qui ne touche aucune zone vendeuse) : sur les 222 bougies après son déploiement (23:16), 82 % de bonnes prédictions, contre 80 % pour « jamais bleu ». 20 des 44 bougies bleues sont baissières. **Règle presque inutile.**
  - **Constat :** une bougie a toutes ses zones bleues, ou aucune (0 cas mixte sur 77 bougies bleues). Une bougie qui ne touche aucune zone PA déjà affichée est bleue 15 fois sur 16.
  - **Règle trouvée : toutes les zones d'une bougie sont bleues quand sa clôture ne tombe dans aucune zone PA déjà affichée**, quel que soit le sens de la bougie.
    - Clôture hors de toute zone : bleue 55 fois sur 70. Clôture dans une zone : bleue 22 fois sur 288.
    - **89,7 %** de bougies bien classées, contre 84 % pour l'ancienne règle et 78,5 % pour « jamais bleu ». Stable : 84 % avant 23:16, 93 % après.
    - Variantes moins bonnes : ne compter que les zones récentes (1 à 30 bougies : 34 à 81 %), contact par la mèche ou par le corps, exceptions selon la couleur de la zone (73 à 86 %).
  - **Limite connue :** l'original affiche jusqu'à 51 zones PA (37 en médiane), Flow Feed au plus 25 (« Zones PA actives max »). Avec moins de zones, la clôture tombe plus souvent dehors, donc Flow Feed mettra un peu plus de bleu. **À mesurer :** le nombre de zones et leur règle de suppression.
  - **Déployé :** Flow Feed `fb3a18cfe8da` (0 erreur), enregistré. Flow Feed construit ses PA à partir des ticks reçus en direct : la mise à jour l'a remis à zéro, et la vérification sur le graphique se fera sur les bougies suivantes.
- **05:41-06:05, suppression des zones PA de TMM2 (432 zones supprimées, 19:00-05:40).**
  - **Contrôle en direct de la règle bleue :** seulement 4 bougies avec des PA depuis la remise à zéro de 05:15, dont 2 bleues en trop dans Flow Feed. Attendu : sans zones anciennes, la clôture tombe plus souvent hors zone. Trop peu de données pour conclure.
  - **Règle de suppression mesurée sur l'original** (âge à la suppression comparé à la première clôture de chaque côté, à une bougie près) :
    - zone vendeuse (rouge) supprimée à la **première clôture au-dessus** : 172 sur 172 ;
    - zone acheteuse (verte) supprimée à la **première clôture en dessous** : 182 sur 183 ;
    - zone bleue supprimée à la clôture qui met le prix **de son second côté** (au-dessus et en dessous, dans n'importe quel ordre) : 74 sur 77.
    - Une mèche à travers la zone ne suffit pas.
  - **Écart avec Flow Feed :** il supprimait une zone dès qu'une mèche la traversait, et en gardait 25 au plus. D'où 19 zones affichées contre 50 pour l'original (51 au maximum, 37 en médiane).
  - **Déployé :** Flow Feed `ef6e10867e7b` (0 erreur), enregistré. Suppression à la clôture selon la couleur, suivi des clôtures au-dessus et en dessous pour les zones bleues, plafond par défaut passé à 60 zones (vérifié sur l'instance : 60). Comme la règle bleue dépend des zones affichées, elle devrait aussi coller davantage. Vérification en direct au prochain cycle.
- **06:09-06:20, contrôle en direct des PA de TMM2 après la mise à jour de 05:46.**
  - **Sur le graphique :** Flow Feed affiche 6 zones contre 51 pour l'original. Sur les 6 bougies PA communes, le bleu concorde 1 fois ; Flow Feed met du bleu en trop 5 fois.
  - **Cause : l'historique, pas la règle.**
    - Les deux scripts captent les ticks en direct (moteur `varip`, section 1) : chaque rechargement repart de zéro. L'original tourne depuis 19:00 ; Flow Feed redémarre à chaque mise à jour, la dernière à 05:46.
    - Règle bleue rejouée sur les zones de l'original : avec **toutes** ses zones, elle prédit le bleu de l'original sur **12 bougies sur 12** depuis 05:46. Avec ses seules zones nées après 05:46, elle se trompe 8 fois, exactement comme Flow Feed.
    - La nuit, le prix reste dans une fourchette étroite : les zones vieilles de plusieurs heures restent sous les clôtures et comptent.
  - **Conséquence pratique :** pour comparer, ou pour utiliser Flow Feed comme l'original, il faut le charger en même temps que l'original et ne plus le recharger. Toute mise à jour du script efface ses zones.
  - **Écart restant sur la détection** (6 zones récentes de l'original absentes de Flow Feed sur 11) : c'est la limite déjà connue de la grille PA (section du journal de 01:53).
- **06:36-07:00, règle des SL triggers, contrôle hors échantillon puis révision (40 icônes, 14:16-06:33).**
  - **Hors échantillon :** sur les 11 icônes apparues après la mise au point de 02:48, la règle « volume ≥ 1,2× la moyenne des 10 » n'en retrouve que **3**, avec 9 fausses alertes de plus. Le seuil de volume, déjà jugé fragile, était surajusté.
  - **Piste « bougie sans mèche » :** 7 nouvelles icônes sur 11 clôturent pile sur leur extrême. Mais une règle « clôture sur l'extrême + nouveau plus haut / bas » plafonne à F1 0,45, contre 0,52 pour la règle en place. **Écartée.**
  - **Nouvelle recherche en grille** sur les 40 icônes (nouvel extrême sur 10 à 60 bougies, corps, volume face à 5 à 50 bougies, range) :
    - **Meilleure règle :** nouveau plus haut / bas sur **40** bougies, corps ≥ 60 %, range ≥ **1,5×** la moyenne des 20, **sans condition de volume**. 21 icônes retrouvées, **10 fausses alertes**, contre 20 et 17 pour la règle en place.
    - Le seuil de volume n'apporte rien : le même score s'obtient quelle que soit la moyenne de référence.
  - **Contrôle par moitiés :**

    | Règle | Première moitié (20 icônes) | Seconde moitié (20 icônes) |
    |---|---|---|
    | Nouvelle règle | 11 retrouvées, 4 fausses | 10 retrouvées, 6 fausses |
    | Règle remplacée | 11 retrouvées, 6 fausses | 9 retrouvées, 11 fausses |

    La nouvelle règle est meilleure sur les deux moitiés, et plus simple. Ajuster sur une moitié pour tester sur l'autre reste instable (F1 0,42 à 0,49) : environ la moitié des icônes n'est pas expliquée par la bougie seule.
  - **Déployé :** Flow Map `12f54dcfb9fc` (0 erreur, 0 avertissement), enregistré. Nouvel input « Range min (x moyenne 20) » = 1,5, volume min = 0. Sur le graphique : exactement 21 icônes justes et 10 fausses, comme la simulation.
- **07:05-07:15, flow score des zones, contrôle hors échantillon (13 nouvelles zones, 03:30-06:54).**
  - **Résultat :** la formule de 03:20 (2 × (V5 ÷ moyenne 20)^1,5) donne une erreur moyenne de ×1,58 sur ces 13 zones, contre ×1,46 attendu en validation croisée. **Elle tient.** Exemples (original → Flow Map) : 7 → 9, 8 → 14, 2 → 2, 124 → 88, 30 → 23, 290 → 188.
  - **Biais visible :** les gros scores sont un peu sous-estimés (432 → 129, 164 → 72, 144 → 96).
  - **Réajustement sur les 29 zones :** exposant 1,65 et facteur 1,68, erreur 0,36 contre 0,37 pour la formule en place. Fenêtre de 5 bougies et moyenne de 20 confirmées comme meilleur choix (3, 4 ou 6 bougies et moyennes de 10 ou 50 : moins bien). **Gain négligeable, Flow Map inchangé.**

**07:31, contrôle en direct des PA de Flow Feed (depuis son redémarrage de 05:46).**
  - Original : 56 zones affichées, dont 31 nées depuis 05:46. Flow Feed : 12 zones.
  - 3 boîtes identiques (même bougie, mêmes bornes à 0,02 près), dont 1 de la même couleur.
  - Sur les 8 bougies où les deux scripts ont une PA, la couleur bleue concorde sur 3. Flow Feed met du bleu en trop à 05:46, 06:02, 06:03, 06:05 et 07:30.
  - **Explication :** la règle bleue « clôture dans aucune zone » dépend des zones déjà présentes ; Flow Feed n'a pas les zones d'avant 05:46 que l'original garde, et il détecte moins de PA (grille de détection, limite de données). Pas de changement de code.

**07:58, contrôle hors échantillon de la règle SL (icônes nées après sa mise au point, 06:40-07:58).**
  - Original : 3 icônes (⛔ 06:44, ⛔ 06:52, ✳️ 07:11). Flow Map : 2 icônes (06:44 et 06:52), toutes deux justes.
  - **2 sur 3 retrouvées, 0 fausse alerte** (l'ancienne règle n'en retrouvait que 3 sur 11 hors échantillon). Le 07:11 manqué reste dans la moitié « non explicable par la bougie seule ». Pas de changement de code.

**08:24, même contrôle prolongé (06:40-08:24).** Une nouvelle icône ✳️ à 08:00 chez l'original, retrouvée par Flow Map sur la même bougie. **Total hors échantillon : 3 sur 4, 0 fausse alerte.**

**08:50, même contrôle (06:40-08:50).** Deux nouvelles icônes chez l'original : ⛔ 08:30 (manquée) et ✳️ 08:48 (retrouvée). **Total hors échantillon : 4 sur 6, 0 fausse alerte** (règle prudente : elle rate un tiers des icônes mais n'en invente pas).

## 6. Pour aller plus loin (et valider les hypothèses)

1. Comparaison côte à côte avec l'original : faite pour TMM2 (section 5 bis) et pour la TPC de TMM1 (section 5 quater). Niveaux, fill counts et SL triggers de TMM1 : section 5 quinquies. Filtre des zones et éléments de TMM2 : section 5 sexies. Flow, police du tableau et CS : section 5 septies. Private Auctions et délai des zones grises : section 5 octies. Cycle de vie des zones grises : section 5 nonies. Icônes, bord gauche des zones et taille des bulles : section 5 decies. Niveaux MTF : section 5 undecies. Zones bleues des PA : section 5 duodecies. Ce qui est décodé, les mesures par élément et ce qui reste : **section 7 (bilan final du 29/11 09:30)**.
2. ~~Lire la liste des paramètres de l'original~~ : fait (section 4 bis). Ils n'exposent aucun paramètre d'algorithme, donc le calibrage interne ne peut s'estimer que par comparaison visuelle.
3. **Backtest des signaux** : taux de réaction des zones intactes vs testées, des PA bleues vs vertes / rouges, des SL triggers. C'est la seule façon de savoir si le « flow score » apporte quelque chose.

## 7. Bilan final de la session autonome (29/11/2026, 09:30)

Versions finales : **Flow Map `77f02e0813e1`** (TMM1) et **Flow Feed `ef6e10867e7b`** (TMM2), 0 erreur et 0 avertissement, enregistrées en privé sous « Flow Map [RE] » et « Flow Feed [RE] ». Rien n'a été publié, les réglages des originaux n'ont pas été modifiés durablement.

### TMM2 (The Feed) contre l'original

| Élément | Mesure | État |
|---|---|---|
| Tableau : Flow | 42 lignes sur 42 identiques en direct | Décodé |
| Tableau : police (divergence) | 41 sur 42 | Décodé |
| Tableau : couleurs, CS, TMA | identiques en direct | Décodé |
| Taille des bulles | seuil décodé (section 5 decies) | Décodé |
| Bulle sur la bonne ligne | 11 sur 20 (même limite que l'original : côté du tick) | Limite de données |
| Sélection des Private Auctions | 76 % des états (294) en soirée, 59,5 % sur la nuit | Limite de données (grille de prix) |
| Couleur bleue des PA (« clôture dans aucune zone ») | **89,7 %** des 358 bougies ; 12 sur 12 avec les zones de l'original | Décodé à ~90 % |
| Suppression des PA | rouges 172/172, vertes 182/183, bleues 74/77 (à une bougie près) | Décodé (99 %) |
| Historique des PA | repart de zéro à chaque rechargement (moteur en direct, comme l'original) | Par nature |

### TMM1 (The Map) contre l'original

| Élément | Mesure | État |
|---|---|---|
| TPC (True Price) | formule exacte en 1 min ; couleur 301/301 en 5 min, 99,7 % en 15 min | Décodé |
| Zones : bornes | range exact d'une bougie (18/18) | Décodé |
| Zones : bougies candidates acceptées / refusées | 49 sur 51 (96 %) | Décodé à 96 % |
| Zones grises : délai et sort (côté, suppression) | 37 sur 41 (90 %) | Décodé à 90 % |
| 10 niveaux affichés par côté, icônes | identiques | Décodé |
| Flow score | formule 2 × (V5 ÷ moy. 20)^1,5 : erreur ×1,4 sur l'échantillon, ×1,6 hors échantillon | Approché, pas exact |
| Bord gauche des zones colorées | 11 sur 33 | Non décodé |
| SL triggers | 21 sur 40 retrouvés, 10 fausses alertes ; hors échantillon (06:40-08:50) : 4 sur 6, 0 fausse alerte. Règle révisée à 10:55 : 15 sur 20 sur les icônes BTC de son réglage, mais **37 sur 85 (44 %), 25 fausses alertes** sur BTC + ES + NQ + YM (12:25) | Approché (~45 %) |
| Niveaux MTF : règle de naissance | même règle que le TF courant (4 sur 4) | Décodé |
| MTF : ordre en cas de chevauchement, score MTF | non étudiés (MTF désactivés par défaut chez l'original) | Non décodé |

### Où on en est

- **Aspect visuel et tableau : environ 95 %.** Tout ce qu'on voit à l'écran a la même forme, les mêmes couleurs et les mêmes règles d'affichage.
- **Signaux : environ 80-85 %.** Zones, sorts des zones, PA bleues et suppressions sont reproduits à 90 % ou plus. Le flow score n'est qu'approché, les SL triggers sont retrouvés à un peu plus de la moitié, le bord gauche reste faux deux fois sur trois.
- **99 % n'est pas atteignable de l'extérieur.** Les écarts restants viennent de données que l'original voit et que Pine ne donne pas (ticks complets côté acheteur / vendeur, ordre exact des mises à jour), ou de règles internes sans trace visible (bord gauche, moitié des SL).

### Ce qui reste, par ordre d'intérêt

1. SL triggers : la moitié des icônes ne s'explique pas par la bougie seule. Piste : volume au tick au moment de la cassure.
2. Flow score exact : même piste (volume acheteur / vendeur au tick entre la naissance et la coloration).
3. Bord gauche des zones colorées (11 sur 33) : aucune règle simple ne tient, abandonné.
4. 4 zones grises supprimées à la 4e bougie (00:02, 03:20, 03:48, 04:11) et 3 refus inexpliqués (00:24, 01:17, 03:45).
5. MTF : ordre entre niveaux qui se chevauchent et score MTF.

Contrôle en direct de 09:30 non fait : le panneau du navigateur était fermé à ce moment-là. Les mesures ci-dessus s'arrêtent au relevé de 08:50, sauf la ligne SL.

### Reprise du 29/11, 10:50-10:55 : SL triggers

- **Données :** graphique rouvert (les relevés en mémoire de la nuit sont perdus, l'historique chargé commence à 00:01). L'original affiche ses 20 dernières icônes : 06:05-10:52.
- **Ce que ratait la règle en place (10 sur 20, 4 fausses alertes) :** trois icônes sur des bougies à très gros volume mais corps moyen ou petit (06:21 : corps 0,43, volume 5,3× la moyenne des 10 ; 08:30 : 0,58 et 7,3× ; 08:52 : 0,20 et 7,8×), et des bougies sans mèche au range moyen (06:33, 07:11, 08:50, 08:51, 10:11, 10:15).
- **Recherche sur une grille** (période 10 à 60, corps 0,5 à 0,7, range 1 à 2×, branche « sans mèche », branche « volume fort » 4 à 7× ou absente) : la période de 40 bougies ressort partout. **Meilleure règle :** nouvel extrême sur 40 + bougie dans le sens, puis (corps ≥ 60 % et range ≥ 1,25× la moyenne des 20) **ou** volume ≥ 5× la moyenne des 10. **15 sur 20, 6 fausses alertes.** Les voisins (volume 4 à 7×, range 1 à 1,5×) donnent 13 à 15 retrouvées pour 5 à 7 fausses alertes : résultat stable. La branche « sans mèche » n'apporte rien (trop de bougies sans mèche sans icône).
- **Déployé :** Flow Map `77f02e0813e1` (0 erreur, 0 avertissement), enregistré. Nouvel input « Volume fort (x moyenne 10), déclenche seul » = 5 ; range min = 1,25. Sur le graphique : exactement 15 justes et 6 fausses, comme la simulation. Restent manquées 06:33, 07:11, 08:50, 10:11, 10:15 (toutes sans mèche, range sous la moyenne).
- **Réserve :** réglée sur ces 20 icônes seulement ; à revérifier sur les prochaines.

**11:12, SL manqués « sans mèche » : deux pistes, deux échecs.**
  - Les 6 icônes manquées n'ont pas vraiment zéro mèche (corps 0,995 et plus, arrondi à 1) ; parmi les bougies strictement sans mèche qui font un extrême sur 10 bougies ou plus, 2 sur 14 seulement portent une icône. Surtout, 5 des 6 manquées ne font **pas** de nouvel extrême sur 40 bougies (seulement sur 10 à 28).
  - **Cassure d'un pivot non encore pris** (force 2 à 8, 1 à 3 pivots pris, avec ou sans corps / range minimum) : au mieux 8 retrouvées pour 6 fausses alertes. **Rejeté.**
  - **Branche de plus « corps ≥ 0,9 et extrême sur 8 à 25 bougies »** : 18 retrouvées mais 10 fausses alertes (règle en place : 15 et 6). Bilan net moins bon. **Rejeté, Flow Map inchangé.**

**11:39, contrôle hors échantillon de la règle du 10:55 (icônes après 10:52).**
  - Une seule icône chez l'original : ✳️ à 11:19. Flow Map en met une à 11:17, deux bougies plus tôt. **0 sur 1, 1 fausse alerte.**
  - 11:17 : plus bas sur plus de 300 bougies (58 300 tout rond), volume 15,8× la moyenne des 10, corps 0,52 : c'est la branche « volume fort » qui déclenche. L'original n'y met rien.
  - 11:19 : nouveau plus bas sous celui de 11:17, corps 0,52, range 3,6×, volume 3,2× : l'original y met l'icône, notre règle non (corps sous 0,6).
  - **Piste notée :** l'original semble marquer la bougie qui casse le plus bas d'une bougie de capitulation précédente (stops placés juste sous ce plus bas), plutôt que la capitulation elle-même. Un seul cas : à confirmer avant tout changement.

**12:05, piste « cassure d'une capitulation » testée : échec.**
  - 25 icônes connues (5 nouvelles depuis 10:52). Règle en place : **17 sur 25, 7 fausses alertes** ; sur les 5 icônes postérieures à son réglage : 2 retrouvées, 1 fausse alerte.
  - Branche ajoutée « nouvel extrême sur 40 bougies dans les 2 à 8 bougies qui suivent une bougie à volume ≥ 3, 5 ou 8× la moyenne, elle-même nouvel extrême » (avec ou sans sens imposé, avec ou sans la branche volume fort) : au mieux 18 retrouvées et 8 fausses alertes. **Aucun gain net, rejeté, Flow Map inchangé.**

Boucle arrêtée à 12:10 à la demande de l'utilisateur, pour passer au test sur les indices US.

### Test sur 3 indices US (29/11, 12:10-12:25, données CME différées, historique du vendredi 27/11)

- **Méthode :** le graphique BTC a été passé tour à tour sur ES1!, NQ1! et YM1! (1 min, données différées gratuites), le temps de relever l'original TMM1 et Flow Map, puis remis sur BINANCE:BTCUSDT (vérifié : 4 études OK). Marché fermé (dimanche) : seule la partie historique de TMM1 se compare ; TMM2 (moteur en direct) devra attendre la réouverture du CME (00:00 heure de Paris).
- **SL triggers, règle en place (Flow Map `77f02e0813e1`) :**

  | Marché | Retrouvées | Fausses alertes |
  |---|---|---|
  | BTCUSDT | 17 / 25 | 7 |
  | ES | 5 / 20 | 7 |
  | NQ | 9 / 20 | 7 |
  | YM | 6 / 20 | 4 |
  | **Total** | **37 / 85 (44 %)** | 25 |

  La règle réglée sur BTC **ne se transpose pas** aux indices (20 sur 60).
- **Ce que montrent les indices :** sur ES, l'original pose des icônes en série sur des bougies consécutives pendant une tendance (16:08 à 16:40, 11 icônes ⛔), souvent à petit corps (0,2-0,4) et range sous la moyenne, et parfois sur des bougies qui ne font **pas** de nouvel extrême (15:32, 16:40). La règle de l'original n'est donc pas « bougie de cassure forte ».
- **Hypothèse testée : passage du prix à travers une zone candidate adverse** (bougie à petit corps et longue mèche, premier franchissement de son haut / bas, avec ou sans clôture au-delà, âge 2 à 600 bougies) : au mieux 44 retrouvées pour **221 fausses alertes**. **Rejeté.**
- **Recherche sur les 4 marchés ensemble** (période 5 à 40, corps 0 à 0,6, range 0 à 1,5×, volume fort 3×, 5× ou absent) : meilleure règle « nouvel extrême sur 40, corps ≥ 0,5, range ≥ 1,5× ou volume ≥ 5× » : **38 sur 85, 17 fausses alertes** (contre 37 et 25). Gain réel mais faible ; la période de 40 bougies ressort sur tous les marchés. **Non déployé** : le plafond de cette famille de règles est vers 45 %, il faut une autre idée.
- **Dispositif pour le test en direct (préparé à 12:45, lancement automatique le 30/11 à 00:07) :** 3 onglets, un par indice : « Anonyme » (4uRPDEQu) sur ES1!, deux copies de mise en page créées pour ce test, « TMM test NQ » (UphVVu4C) sur NQ1! et « TMM test YM » (WPoISRYd) sur YM1!. Chacun porte TMM1 et TMM2 d'origine, Flow Map et Flow Feed (12 études en statut OK). Enregistreurs `window.__EVX` (boîtes, labels, tableau à chaque changement) et `window.__BARS` installés dans les 3 onglets. Contrôles prévus à 18:13 et 22:43, analyse en boucle de 00:07 à 08:00, puis « Anonyme » remis sur BTCUSDT. À supprimer à la fin : les 2 copies de mise en page.
- **Conclusion :** la règle SL reste le principal élément non décodé. Les icônes en série pendant une tendance suggèrent un état qui dure (par exemple « le prix est au-delà d'un niveau de stops tant qu'il n'est pas revenu »), pas une condition sur la seule bougie.

*Usage éducatif. Pas un conseil financier.*
