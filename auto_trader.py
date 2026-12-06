import json
import os
from datetime import datetime
import ccxt
import numpy as np
import pandas as pd
import yfinance as yf

WALLET_FILE = "paper_wallet.json"

COPPIE_CRYPTO = [
    ("BTC/USD", "ETH/USD"),
    ("ETH/USD", "SOL/USD"),
    ("SOL/USD", "AVAX/USD"),
    ("SOL/USD", "NEAR/USD"),
    ("AVAX/USD", "DOT/USD"),
    ("LINK/USD", "DOT/USD"),
    ("LINK/USD", "UNI/USD"),
    ("ADA/USD", "XRP/USD"),
    ("LTC/USD", "BCH/USD"),
    ("ATOM/USD", "DOT/USD"),
]

COPPIE_YAHOO = [
    ("EURUSD=X", "GBPUSD=X"),
    ("AUDUSD=X", "NZDUSD=X"),
    ("USDCAD=X", "USDCHF=X"),
    ("KO", "PEP"),
    ("XOM", "CVX"),
    ("V", "MA"),
    ("JPM", "BAC"),
    ("HD", "LOW"),
    ("PG", "CL"),
    ("CL=F", "BZ=F"),
    ("GC=F", "SI=F"),
]

FEE_RATE_KRAKEN = 0.0020  # 0.20% realistico per eseguito (taker fee)
STEP_DISCESA_BTC = 0.015  # 1.5% di distanza minima tra un lotto BTC e il successivo


def carica_wallet():
    default_w = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "profitto_btc": 0.0,
        "commissioni_totali": 0.0,
        "volume_totale": 0.0,
        "data_avvio": datetime.utcnow().strftime("%Y-%m-%d"),
        "btc_lotti": [],
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "coppie_custom": [],
        "storico_equity": [],
        "log": [],
    }
    if not os.path.exists(WALLET_FILE):
        return default_w
    try:
        with open(WALLET_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in default_w.items():
            if k not in data:
                data[k] = v
        return data
    except Exception:
        return default_w


def salva_wallet(wallet):
    wallet["log"] = wallet.get("log", [])[-60:]
    wallet["storico_chiusi"] = wallet.get("storico_chiusi", [])[-100:]
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(wallet, f, indent=2, ensure_ascii=False)


def log_evento(wallet, msg):
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    wallet.setdefault("log", []).insert(0, f"[{ts}] {msg}")


def get_prezzo_btc_live(exchange):
    for sym in ["BTC/USD", "BTC/USDT"]:
        try:
            t = exchange.fetch_ticker(sym)
            last = float(t.get("last") or t.get("close") or 0)
            if last > 0:
                return last
        except Exception:
            continue
    try:
        df = yf.download("BTC-USD", period="5d", interval="15m", progress=False)
        if df is not None and not df.empty:
            c = df["Close"].iloc[:, 0] if isinstance(df["Close"], pd.DataFrame) else df["Close"]
            val = float(c.dropna().iloc[-1])
            if val > 0:
                return val
    except Exception:
        pass
    return 0.0


def calcola_zscore_crypto(exchange, sym_a, sym_b, finestra=25):
    try:
        sa = sym_a.replace("/USDT", "/USD")
        sb = sym_b.replace("/USDT", "/USD")
        oa = exchange.fetch_ohlcv(sa, timeframe="15m", limit=60)
        ob = exchange.fetch_ohlcv(sb, timeframe="15m", limit=60)
        if not oa or not ob or len(oa) < finestra + 5 or len(ob) < finestra + 5:
            return None
        p1 = pd.Series([float(x[4]) for x in oa])
        p2 = pd.Series([float(x[4]) for x in ob])
        n = min(len(p1), len(p2))
        p1, p2 = p1.iloc[-n:].reset_index(drop=True), p2.iloc[-n:].reset_index(drop=True)
        hedge = float(p1.mean() / p2.mean()) if p2.mean() != 0 else 1.0
        spread = p1 - hedge * p2
        std = float(spread.rolling(finestra).std().iloc[-1])
        if std <= 0 or np.isnan(std):
            return None
        mean = float(spread.rolling(finestra).mean().iloc[-1])
        z = float((spread.iloc[-1] - mean) / std)
        return {"z": z, "pa": float(p1.iloc[-1]), "pb": float(p2.iloc[-1]), "hedge": hedge}
    except Exception:
        return None


def calcola_zscore_yahoo(sym_a, sym_b, finestra=25):
    try:
        dfa = yf.download(sym_a, period="3mo", interval="1d", progress=False)
        dfb = yf.download(sym_b, period="3mo", interval="1d", progress=False)
        if dfa is None or dfb is None or dfa.empty or dfb.empty:
            return None
        ca = dfa["Close"].iloc[:, 0] if isinstance(dfa["Close"], pd.DataFrame) else dfa["Close"]
        cb = dfb["Close"].iloc[:, 0] if isinstance(dfb["Close"], pd.DataFrame) else dfb["Close"]
        df = pd.DataFrame({"a": ca, "b": cb}).dropna()
        if len(df) < finestra + 5:
            return None
        hedge = float(df["a"].mean() / df["b"].mean()) if df["b"].mean() != 0 else 1.0
        spread = df["a"] - hedge * df["b"]
        std = float(spread.rolling(finestra).std().iloc[-1])
        if std <= 0 or np.isnan(std):
            return None
        mean = float(spread.rolling(finestra).mean().iloc[-1])
        z = float((spread.iloc[-1] - mean) / std)
        return {"z": z, "pa": float(df["a"].iloc[-1]), "pb": float(df["b"].iloc[-1]), "hedge": hedge}
    except Exception:
        return None


def esegui_ciclo():
    wallet = carica_wallet()
    exchange = ccxt.kraken({"enableRateLimit": True})
    now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M")

    # 1. GESTIONE BTC MULTI-LOTTO SCAGLIONATO (-1.5% TRA LOTTI) + FEE REALI 0.20%
    prezzo_btc = get_prezzo_btc_live(exchange)
    if prezzo_btc and prezzo_btc > 0:
        lotti_attivi = []
        lotti_esistenti = wallet.get("btc_lotti", [])
        for idx, raw_lotto in enumerate(lotti_esistenti):
            p_acq = float(raw_lotto.get("prezzo_acquisto") or raw_lotto.get("entry_price") or prezzo_btc)
            costo = float(raw_lotto.get("costo_usd") or raw_lotto.get("allocazione") or 1000.0)
            qty = float(raw_lotto.get("qty_btc") or (costo / p_acq if p_acq > 0 else 0.0))
            # Target netto che copre sia +0.9% di guadagno sia lo 0.40% di commissioni A/R
            target_calc = round(max(p_acq + 1000.0, p_acq * 1.013), 2)
            target = float(raw_lotto.get("target_vendita") or raw_lotto.get("target") or target_calc)

            lotto = {
                "id": raw_lotto.get("id", f"BTC-{idx+1}"),
                "data_acquisto": raw_lotto.get("data_acquisto", now_str),
                "prezzo_acquisto": round(p_acq, 2),
                "qty_btc": round(qty, 6),
                "costo_usd": round(costo, 2),
                "target_vendita": round(target, 2),
            }

            if prezzo_btc >= lotto["target_vendita"]:
                ricavo_lordo = lotto["qty_btc"] * prezzo_btc
                fee_sell = round(ricavo_lordo * FEE_RATE_KRAKEN, 2)
                ricavo_netto = ricavo_lordo - fee_sell
                utile_netto = round(ricavo_netto - lotto["costo_usd"], 2)

                wallet["commissioni_totali"] = round(float(wallet.get("commissioni_totali", 0.0)) + fee_sell, 2)
                wallet["volume_totale"] = round(float(wallet.get("volume_totale", 0.0)) + ricavo_lordo, 2)

                if utile_netto > 0:
                    wallet["capitale_disponibile"] = round(float(wallet.get("capitale_disponibile", 0.0)) + lotto["costo_usd"], 2)
                    wallet["profit_vault"] = round(float(wallet.get("profit_vault", 0.0)) + utile_netto, 2)
                    wallet["profitto_btc"] = round(float(wallet.get("profitto_btc", 0.0)) + utile_netto, 2)
                else:
                    wallet["capitale_disponibile"] = round(float(wallet.get("capitale_disponibile", 0.0)) + ricavo_netto, 2)

                wallet.setdefault("storico_chiusi", []).insert(
                    0,
                    {
                        "data": now_str,
                        "strategia": "BTC Multi-Lotto (-1.5% Grid)",
                        "asset": "BTC/USD",
                        "prezzo_in": lotto["prezzo_acquisto"],
                        "prezzo_out": round(prezzo_btc, 2),
                        "fee_usd": fee_sell,
                        "utile_netto": utile_netto,
                    },
                )
                log_evento(wallet, f"VENDUTO {lotto['id']} @ ${prezzo_btc:,.2f} | Fee: ${fee_sell:.2f} | Utile netto in Cassaforte: +${utile_netto:.2f}")
            else:
                lotti_attivi.append(lotto)

        wallet["btc_lotti"] = lotti_attivi

        # Acquisto scaglionato: max 5 lotti da $1.000, nuovo lotto solo se vuoto oppure prezzo sceso almeno del -1.5% rispetto al lotto piu' basso
        max_lotti = 5
        size_lotto = 1000.0
        while len(wallet["btc_lotti"]) < max_lotti and float(wallet.get("capitale_disponibile", 0.0)) >= (size_lotto + 5.0):
            if wallet["btc_lotti"]:
                prezzo_min_attivo = min(l["prezzo_acquisto"] for l in wallet["btc_lotti"])
                soglia_prossimo_ingresso = prezzo_min_attivo * (1.0 - STEP_DISCESA_BTC)
                if prezzo_btc > soglia_prossimo_ingresso:
                    break

            fee_buy = round(size_lotto * FEE_RATE_KRAKEN, 2)
            qty_netta = (size_lotto - fee_buy) / prezzo_btc
            target_v = round(max(prezzo_btc + 1000.0, prezzo_btc * 1.013), 2)
            nuovo_id = f"BTC-{datetime.utcnow().strftime('%H%M%S')}-{len(wallet['btc_lotti']) + 1}"

            wallet["capitale_disponibile"] = round(float(wallet["capitale_disponibile"]) - size_lotto, 2)
            wallet["commissioni_totali"] = round(float(wallet.get("commissioni_totali", 0.0)) + fee_buy, 2)
            wallet["volume_totale"] = round(float(wallet.get("volume_totale", 0.0)) + size_lotto, 2)
            wallet["btc_lotti"].append(
                {
                    "id": nuovo_id,
                    "data_acquisto": now_str,
                    "prezzo_acquisto": round(prezzo_btc, 2),
                    "qty_btc": round(qty_netta, 6),
                    "costo_usd": size_lotto,
                    "target_vendita": target_v,
                }
            )
            log_evento(wallet, f"ACQUISTATO {nuovo_id} ($1,000) @ ${prezzo_btc:,.2f} (Fee: ${fee_buy:.2f}) -> Target: ${target_v:,.2f}")

    # 2. GESTIONE POSIZIONI PAIRS TRADING APERTE (Z-SCORE EXIT <= 0.15 O STOP-LOSS >= 3.20)
    nuove_aperte = []
    for raw_pos in wallet.get("posizioni_aperte", []):
        sa = raw_pos.get("asset_a", "BTC/USD")
        sb = raw_pos.get("asset_b", "ETH/USD")
        mkt = raw_pos.get("mercato", "crypto")
        direzione = raw_pos.get("direzione", "LONG_SPREAD")
        z_entry = float(raw_pos.get("z_entry", 1.2))
        alloc = float(raw_pos.get("allocazione", 600.0))

        dati = calcola_zscore_crypto(exchange, sa, sb) if mkt == "crypto" else calcola_zscore_yahoo(sa, sb)
        if dati is None:
            nuove_aperte.append(raw_pos)
            continue

        z_now = float(dati["z"])
        chiudi = False
        motivo = ""
        if direzione == "LONG_SPREAD" and z_now >= -0.15:
            chiudi, motivo = True, "Take Profit Mean-Reversion"
        elif direzione == "SHORT_SPREAD" and z_now <= 0.15:
            chiudi, motivo = True, "Take Profit Mean-Reversion"
        elif abs(z_now) >= 3.20:
            chiudi, motivo = True, "Stop-Loss Protezione"

        if chiudi:
            delta_z = (z_now - z_entry) if direzione == "LONG_SPREAD" else (z_entry - z_now)
            fee_tot = round(alloc * (FEE_RATE_KRAKEN * 2.0), 2)
            pnl_lordo = alloc * 0.030 * delta_z
            pnl_netto = round(pnl_lordo - fee_tot, 2)

            wallet["commissioni_totali"] = round(float(wallet.get("commissioni_totali", 0.0)) + fee_tot, 2)
            wallet["volume_totale"] = round(float(wallet.get("volume_totale", 0.0)) + alloc, 2)

            if pnl_netto > 0:
                wallet["capitale_disponibile"] = round(float(wallet.get("capitale_disponibile", 0.0)) + alloc, 2)
                wallet["profit_vault"] = round(float(wallet.get("profit_vault", 0.0)) + pnl_netto, 2)
            else:
                wallet["capitale_disponibile"] = round(float(wallet.get("capitale_disponibile", 0.0)) + max(0.0, alloc + pnl_netto), 2)

            wallet.setdefault("storico_chiusi", []).insert(
                0,
                {
                    "data": now_str,
                    "strategia": f"Pairs ({motivo})",
                    "asset": f"{sa} / {sb}",
                    "prezzo_in": round(z_entry, 2),
                    "prezzo_out": round(z_now, 2),
                    "fee_usd": fee_tot,
                    "utile_netto": pnl_netto,
                },
            )
            log_evento(wallet, f"CHIUSO PAIR {sa}/{sb} ({motivo}) | Z: {z_entry:+.2f}->{z_now:+.2f} | Fee: ${fee_tot:.2f} | Net: {pnl_netto:+.2f}$")
        else:
            raw_pos["z_attuale"] = round(z_now, 2)
            nuove_aperte.append(raw_pos)

    wallet["posizioni_aperte"] = nuove_aperte

    # 3. APERTURA NUOVE POSIZIONI PAIRS TRADING (SOGLIA |Z| >= 1.15)
    max_posizioni = 8
    size_pair = 600.0
    coppie_attive_set = {(p.get("asset_a"), p.get("asset_b")) for p in wallet["posizioni_aperte"]}

    candidati = []
    for sa, sb in COPPIE_CRYPTO:
        candidati.append({"asset_a": sa, "asset_b": sb, "mercato": "crypto", "soglia": 1.15})
    for sa, sb in COPPIE_YAHOO:
        candidati.append({"asset_a": sa, "asset_b": sb, "mercato": "yahoo", "soglia": 1.15})
    for c in wallet.get("coppie_custom", []):
        candidati.append(
            {
                "asset_a": c.get("asset_a"),
                "asset_b": c.get("asset_b"),
                "mercato": c.get("mercato", "crypto"),
                "soglia": float(c.get("soglia", 1.15)),
            }
        )

    for cand in candidati:
        if len(wallet["posizioni_aperte"]) >= max_posizioni:
            break
        if float(wallet.get("capitale_disponibile", 0.0)) < (size_pair + 5.0):
            break
        sa, sb, mkt, soglia = cand["asset_a"], cand["asset_b"], cand["mercato"], cand["soglia"]
        if not sa or not sb or (sa, sb) in coppie_attive_set:
            continue

        dati = calcola_zscore_crypto(exchange, sa, sb) if mkt == "crypto" else calcola_zscore_yahoo(sa, sb)
        if dati is None:
            continue

        z_val = float(dati["z"])
        if abs(z_val) >= soglia and abs(z_val) < 3.0:
            direzione = "LONG_SPREAD" if z_val <= -soglia else "SHORT_SPREAD"
            wallet["capitale_disponibile"] = round(float(wallet["capitale_disponibile"]) - size_pair, 2)
            wallet["volume_totale"] = round(float(wallet.get("volume_totale", 0.0)) + size_pair, 2)
            wallet["posizioni_aperte"].append(
                {
                    "data_apertura": now_str,
                    "asset_a": sa,
                    "asset_b": sb,
                    "mercato": mkt,
                    "direzione": direzione,
                    "z_entry": round(z_val, 2),
                    "z_attuale": round(z_val, 2),
                    "allocazione": size_pair,
                }
            )
            coppie_attive_set.add((sa, sb))
            log_evento(wallet, f"APERTO PAIR {sa}/{sb} [{direzione}] @ Z={z_val:+.2f} ($600)")

    # 4. REGISTRAZIONE CURVA EQUITY
    val_btc = sum(float(l.get("costo_usd", 0.0)) for l in wallet.get("btc_lotti", []))
    val_pairs = sum(float(p.get("allocazione", 0.0)) for p in wallet.get("posizioni_aperte", []))
    patrimonio = round(float(wallet.get("capitale_disponibile", 0.0)) + float(wallet.get("profit_vault", 0.0)) + val_btc + val_pairs, 2)
    wallet.setdefault("storico_equity", []).append({"data": now_str, "patrimonio": patrimonio})
    wallet["storico_equity"] = wallet["storico_equity"][-300:]

    salva_wallet(wallet)
    return wallet


if __name__ == "__main__":
    esegui_ciclo()
