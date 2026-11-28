"""
Parallèle TMM2 original vs Flow Feed [RE] vs transactions réelles Binance.

Entrées :
  capture.json  : export de l'enregistreur TradingView (bougies, bulles, tableau, TMA)
  trades.json   : aggTrades Binance BTCUSDT (champ m = True si l'acheteur est maker,
                  donc le VENDEUR est l'agresseur)
Sortie : resultats.json + résumé texte sur la sortie standard.

Note : l'analyse du 28/11/2026 (section 5 bis du rapport) a été faite directement dans la page
TradingView. Ce script n'a pas servi et ne corrige pas le décalage d'horloge du PC (15,8 s de
retard sur Binance ce jour-là) : ajoutez ce décalage aux horodatages locaux avant de l'utiliser.
"""
import json
import math
import re
import statistics as st
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
TICK = 0.01


def fetch_trades(t0_ms, t1_ms):
    out, start = [], t0_ms
    while start < t1_ms:
        end = min(start + 3_600_000 - 1, t1_ms)
        url = f"https://api.binance.com/api/v3/aggTrades?symbol=BTCUSDT&startTime={start}&endTime={end}&limit=1000"
        batch = json.load(urllib.request.urlopen(url, timeout=30))
        while batch:
            out += batch
            if len(batch) < 1000:
                break
            url = f"https://api.binance.com/api/v3/aggTrades?symbol=BTCUSDT&fromId={batch[-1]['a'] + 1}&limit=1000"
            batch = [b for b in json.load(urllib.request.urlopen(url, timeout=30)) if b["T"] <= end]
        start = end + 1
    seen, uniq = set(), []
    for t in out:
        if t["a"] not in seen:
            seen.add(t["a"])
            uniq.append(t)
    return sorted(uniq, key=lambda t: t["a"])


def color_side(abgr):
    """Couleurs TradingView en 0xAABBGGRR : vert (29,160,95) = acheteur, rouge (212,15,15) = vendeur."""
    if abgr is None:
        return 0
    r, g = abgr & 0xFF, (abgr >> 8) & 0xFF
    return 1 if g > r else -1 if r > g else 0


def num(s):
    m = re.search(r"[-+]?\d+(?:[.,]\d+)?", s or "")
    return float(m.group(0).replace(",", ".")) if m else None


def corr(x, y):
    if len(x) < 3:
        return None
    mx, my = st.mean(x), st.mean(y)
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return None if sx == 0 or sy == 0 else sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)


def main():
    cap = json.load(open(HERE / "capture.json", encoding="utf-8"))
    bars = {int(k): v for k, v in cap["bars"].items()}
    t_first = min(int(k) for k in cap["labels"]["tmm"]) if cap["labels"]["tmm"] else min(bars)
    t0 = (min(bars) - 60) * 1000
    t1 = cap["end"] + 5000
    tp = HERE / "trades.json"
    if tp.exists() and "--refetch" not in sys.argv:
        trades = json.load(open(tp))
    else:
        trades = fetch_trades(t0, t1)
        json.dump(trades, open(tp, "w"))
    for t in trades:
        t["p"], t["q"] = float(t["p"]), float(t["q"])
        t["side"] = -1 if t["m"] else 1          # m=True : vendeur agresseur
        t["n"] = t["l"] - t["f"] + 1             # nombre de trades bruts regroupés
        t["bar"] = (t["T"] // 60000) * 60
    by_bar = defaultdict(list)
    for t in trades:
        by_bar[t["bar"]].append(t)

    res = {"n_trades": len(trades)}

    # 1. Même flux de données ? Volume TradingView vs Binance par bougie (bougies complètes).
    vol_rows = []
    for bt, v in sorted(bars.items()):
        if bt in by_bar and bt * 1000 >= t0 + 60000 and (bt + 60) * 1000 <= t1 - 5000:
            vol_rows.append((bt, v[5], sum(t["q"] for t in by_bar[bt])))
    res["volume_tv_vs_binance"] = [{"bar": b, "tv": round(a, 5), "binance": round(c, 5)} for b, a, c in vol_rows]

    # 2. Bulles : max acheteurs / max vendeurs par bougie.
    def real_rows(bt, row):
        rows = defaultdict(lambda: [0.0, 0.0, 0, 0])   # buyQty, sellQty, buyCount, sellCount
        lo = min(t["p"] for t in by_bar[bt])
        for t in by_bar[bt]:
            k = int((t["p"] - lo) // row)
            i = 0 if t["side"] == 1 else 1
            rows[k][i] += t["q"]
            rows[k][2 + i] += t["n"]
        return lo, rows

    bubbles = []
    for key in ("tmm", "ff"):
        for bt_s, snap in cap["labels"][key].items():
            bt = int(bt_s)
            if bt not in by_bar or bt not in bars:
                continue
            closed = (bt + 60) * 1000 <= snap["at"] + 2000
            for it in snap["items"]:
                tt = it.get("tt") or ""
                side = 1 if re.search(r"(?i)buy|achet", tt) else -1 if re.search(r"(?i)sell|vend", tt) else 0
                if side == 0:
                    continue
                y, val = it["y"], num(tt)
                hi, lo = bars[bt][2], bars[bt][3]
                # Volume réel dans une fenêtre de +-0.5 % du range autour de la bulle.
                half = max((hi - lo) * 0.05, TICK)
                near = [t for t in by_bar[bt] if abs(t["p"] - y) <= half]
                bq = sum(t["q"] for t in near if t["side"] == side)
                bn = sum(t["n"] for t in near if t["side"] == side)
                bc = sum(1 for t in near if t["side"] == side)
                # Prix réel du max du même côté (lignes de 10 % du range).
                row = max((hi - lo) / 10, TICK)
                lo0, rows = real_rows(bt, row)
                i = 0 if side == 1 else 1
                kmax = max(rows, key=lambda k: rows[k][i]) if rows else None
                pmax = lo0 + (kmax + 0.5) * row if kmax is not None else None
                bubbles.append({"ind": key, "bar": bt, "closed": closed, "side": side, "y": y, "val": val, "size": it.get("sz"),
                                "real_qty_near": round(bq, 5), "real_aggtrades_near": bc, "real_trades_near": bn,
                                "real_max_price": pmax, "dist_to_real_max_pct_range": None if pmax is None or hi == lo else round(abs(y - pmax) / (hi - lo) * 100, 1)})
    res["bubbles"] = bubbles

    def summarize_bubbles(key):
        b = [x for x in bubbles if x["ind"] == key and x["closed"] and x["val"] is not None]
        if not b:
            return None
        vals = [abs(x["val"]) for x in b]
        out = {"n": len(b), "valeurs_entieres": all(float(v).is_integer() for v in vals),
               "dist_moy_au_vrai_max_pct_range": round(st.mean(x["dist_to_real_max_pct_range"] for x in b if x["dist_to_real_max_pct_range"] is not None), 1)}
        for f in ("real_qty_near", "real_aggtrades_near", "real_trades_near"):
            out["corr_" + f] = None if corr(vals, [x[f] for x in b]) is None else round(corr(vals, [x[f] for x in b]), 3)
        return out

    res["bubbles_summary"] = {"tmm": summarize_bubbles("tmm"), "ff": summarize_bubbles("ff")}

    # 3. Tableau des transactions : chaque ligne nouvelle comparée aux trades Binance au même prix.
    tx = []
    for key in ("tmm", "ff"):
        for ev in cap["tx"][key]:
            price, flow, at = ev["price"], ev["flow"], ev["at"]
            win = [t for t in trades if at - 4000 <= t["T"] <= at and abs(t["p"] - price) < TICK / 2]
            q = sum(t["q"] for t in win)
            qb = sum(t["q"] for t in win if t["side"] == 1)
            real_side = 0 if not win else (1 if qb >= q - qb else -1)
            tx.append({"ind": key, "at": at, "price": price, "flow": flow, "side": color_side(ev.get("bg")), "div": ev.get("div"),
                       "real_qty": round(q, 5), "real_count": len(win), "real_raw": sum(t["n"] for t in win), "real_side": real_side})
    res["tx"] = tx

    def summarize_tx(key):
        r = [x for x in tx if x["ind"] == key and x["real_count"] > 0 and x["flow"] is not None]
        if not r:
            return None
        f = [x["flow"] for x in r]
        out = {"n_lignes": len([x for x in tx if x["ind"] == key]), "n_avec_trades_binance": len(r),
               "cote_correct_pct": round(100 * sum(1 for x in r if x["side"] == x["real_side"]) / len(r), 1),
               "corr_qty": corr(f, [x["real_qty"] for x in r]), "corr_count": corr(f, [x["real_count"] for x in r]),
               "corr_raw": corr(f, [x["real_raw"] for x in r]), "corr_notional": corr(f, [x["real_qty"] * x["price"] for x in r])}
        ratios = [x["flow"] / x["real_qty"] for x in r if x["real_qty"] > 0]
        out["ratio_flow_sur_qty_mediane"] = round(st.median(ratios), 3) if ratios else None
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in out.items()}

    res["tx_summary"] = {"tmm": summarize_tx("tmm"), "ff": summarize_tx("ff")}

    # 4. TMA : comparaison et ATR recalculés sur les bougies TradingView.
    res["tma"] = cap.get("tma", [])
    json.dump(res, open(HERE / "resultats.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ("n_trades", "bubbles_summary", "tx_summary")}, ensure_ascii=False, indent=1))
    print("volume TV vs Binance (5 premières bougies) :", res["volume_tv_vs_binance"][:5])


if __name__ == "__main__":
    main()
