import json
import os
from datetime import datetime
import ccxt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
import yfinance as yf

WALLET_FILE = "paper_wallet.json"
CAPITALE_INIZIALE = 10000.0
FEE_RATE = 0.001  # 0.10% fee per lato

MAX_LOTTI_BTC = 5
SIZE_LOTTO_BTC = 1000.0
DELTA_TARGET_BTC = 1000.0
PCT_TARGET_BTC = 0.009

SOGLIA_Z_IN = 1.15
SOGLIA_Z_OUT = 0.15
STOP_LOSS_Z = 3.20
MAX_POSIZIONI_PAIRS = 8
SIZE_POSIZIONE_PAIRS = 625.0

COPPIE_CRYPTO = [
    ("BTC/USD", "ETH/USD", "BTC/ETH"),
    ("ETH/USD", "SOL/USD", "ETH/SOL"),
    ("SOL/USD", "AVAX/USD", "SOL/AVAX"),
    ("SOL/USD", "NEAR/USD", "SOL/NEAR"),
    ("AVAX/USD", "DOT/USD", "AVAX/DOT"),
    ("LINK/USD", "DOT/USD", "LINK/DOT"),
    ("LINK/USD", "UNI/USD", "LINK/UNI"),
    ("ADA/USD", "XRP/USD", "ADA/XRP"),
    ("ADA/USD", "ALGO/USD", "ADA/ALGO"),
    ("ATOM/USD", "DOT/USD", "ATOM/DOT"),
    ("LTC/USD", "BCH/USD", "LTC/BCH"),
    ("FIL/USD", "ICP/USD", "FIL/ICP"),
    ("AAVE/USD", "UNI/USD", "AAVE/UNI"),
    ("MATIC/USD", "OP/USD", "MATIC/OP"),
    ("ARB/USD", "OP/USD", "ARB/OP"),
    ("APT/USD", "SUI/USD", "APT/SUI"),
]

COPPIE_TRADIZIONALI = [
    ("EURUSD=X", "GBPUSD=X", "EUR/GBP"),
    ("AUDUSD=X", "NZDUSD=X", "AUD/NZD"),
    ("USDCAD=X", "USDCHF=X", "CAD/CHF"),
    ("KO", "PEP", "KO/PEP"),
    ("XOM", "CVX", "XOM/CVX"),
    ("V", "MA", "V/MA"),
    ("JPM", "BAC", "JPM/BAC"),
    ("HD", "LOW", "HD/LOW"),
    ("PG", "CL", "PG/CL"),
    ("CL=F", "BZ=F", "WTI/BRENT"),
    ("GC=F", "SI=F", "GOLD/SILVER"),
]


def get_default_wallet():
    return {
        "capitale_iniziale": CAPITALE_INIZIALE,
        "capitale_disponibile": CAPITALE_INIZIALE,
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


def normalizza_lotto_btc(lotto, idx=1):
    if not isinstance(lotto, dict):
        return None
    prezzo_in = float(
        lotto.get("prezzo_acquisto")
        or lotto.get("prezzo_ingresso")
        or lotto.get("prezzo")
        or lotto.get("entry_price")
        or 0.0
    )
    if prezzo_in <= 0:
        return None
    costo = float(lotto.get("costo_usd") or lotto.get("allocazione") or lotto.get("importo") or SIZE_LOTTO_BTC)
    qty = float(lotto.get("qty_btc") or lotto.get("qty") or (costo / prezzo_in))
    target = float(
        lotto.get("target")
        or lotto.get("target_vendita")
        or lotto.get("take_profit")
        or max(prezzo_in + DELTA_TARGET_BTC, prezzo_in * (1.0 + PCT_TARGET_BTC))
    )
    return {
        "id": lotto.get("id", f"BTC-{idx}"),
        "data_acquisto": lotto.get("data_acquisto") or lotto.get("data_apertura") or datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
        "prezzo_acquisto": round(prezzo_in, 2),
        "qty_btc": round(qty, 8),
        "costo_usd": round(costo, 2),
        "target_vendita": round(target, 2),
    }


def normalizza_posizione_pairs(pos, idx=1):
    if not isinstance(pos, dict):
        return None
    sa = pos.get("asset_a") or pos.get("simbolo_a") or ""
    sb = pos.get("asset_b") or pos.get("simbolo_b") or ""
    if not sa or not sb:
        return None
    alloc = float(pos.get("allocazione") or pos.get("costo_usd") or SIZE_POSIZIONE_PAIRS)
    return {
        "id": pos.get("id", f"PAIR-{idx}"),
        "coppia": pos.get("coppia", f"{sa}/{sb}"),
        "asset_a": sa,
        "asset_b": sb,
        "mercato": pos.get("mercato", "crypto"),
        "direzione": pos.get("direzione", "LONG_SPREAD"),
        "allocazione": round(alloc, 2),
        "z_ingresso": round(float(pos.get("z_ingresso") or pos.get("z_entry") or 1.15), 3),
        "hedge": float(pos.get("hedge") or 1.0),
        "spread_ingresso": float(pos.get("spread_ingresso") or 0.0),
        "data_apertura": pos.get("data_apertura") or datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
    }


def carica_wallet():
    w = get_default_wallet()
    if os.path.exists(WALLET_FILE):
        try:
            with open(WALLET_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                for k in w:
                    if k in raw:
                        w[k] = raw[k]
        except Exception:
            pass

    lotti_puliti = []
    for i, l in enumerate(w.get("btc_lotti", []), 1):
        nl = normalizza_lotto_btc(l, i)
        if nl is not None:
            lotti_puliti.append(nl)
    w["btc_lotti"] = lotti_puliti

    pos_pulite = []
    for i, p in enumerate(w.get("posizioni_aperte", []), 1):
        np_item = normalizza_posizione_pairs(p, i)
        if np_item is not None:
            pos_pulite.append(np_item)
    w["posizioni_aperte"] = pos_pulite

    return w


def salva_wallet(w):
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(w, f, indent=2, ensure_ascii=False)


def aggiungi_log(w, msg):
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    riga = f"[{ts}] {msg}"
    w.setdefault("log", []).insert(0, riga)
    w["log"] = w["log"][:150]


def ottieni_prezzo_btc(exchange):
    try:
        ticker = exchange.fetch_ticker("BTC/USD")
        p = ticker.get("last") or ticker.get("close")
        if p and float(p) > 0:
            return float(p)
    except Exception:
        pass
    try:
        df = yf.download("BTC-USD", period="5d", interval="15m", progress=False)
        if df is not None and not df.empty:
            c = df["Close"].iloc[:, 0] if isinstance(df["Close"], pd.DataFrame) else df["Close"]
            return float(c.dropna().iloc[-1])
    except Exception:
        pass
    return None


def analizza_coppia_crypto(exchange, sa, sb, finestra=25):
    try:
        sa_k = sa.replace("/USDT", "/USD")
        sb_k = sb.replace("/USDT", "/USD")
        oa = exchange.fetch_ohlcv(sa_k, timeframe="15m", limit=80)
        ob = exchange.fetch_ohlcv(sb_k, timeframe="15m", limit=80)
        if not oa or not ob or len(oa) < 40 or len(ob) < 40:
            return None
        s1 = pd.Series([float(x[4]) for x in oa])
        s2 = pd.Series([float(x[4]) for x in ob])
        n = min(len(s1), len(s2))
        s1, s2 = s1.iloc[-n:].reset_index(drop=True), s2.iloc[-n:].reset_index(drop=True)
        _, pval, _ = coint(s1.values, s2.values)
        model = sm.OLS(s1.values, sm.add_constant(s2.values)).fit()
        hedge = float(model.params[1])
        spread = s1 - hedge * s2
        mean = spread.rolling(finestra).mean()
        std = spread.rolling(finestra).std().replace(0, np.nan)
        z_series = (spread - mean) / std
        z_now = float(z_series.dropna().iloc[-1])
        return {
            "z": z_now,
            "hedge": hedge,
            "spread": float(spread.iloc[-1]),
            "pval": float(pval),
            "pa": float(s1.iloc[-1]),
            "pb": float(s2.iloc[-1]),
        }
    except Exception:
        return None


def analizza_coppia_yahoo(sa, sb, finestra=25):
    try:
        dfa = yf.download(sa, period="6mo", interval="1d", progress=False)
        dfb = yf.download(sb, period="6mo", interval="1d", progress=False)
        if dfa is None or dfb is None or dfa.empty or dfb.empty:
            return None
        ca = dfa["Close"].iloc[:, 0] if isinstance(dfa["Close"], pd.DataFrame) else dfa["Close"]
        cb = dfb["Close"].iloc[:, 0] if isinstance(dfb["Close"], pd.DataFrame) else dfb["Close"]
        df = pd.DataFrame({"a": ca, "b": cb}).dropna()
        if len(df) < finestra + 15:
            return None
        _, pval, _ = coint(df["a"].values, df["b"].values)
        model = sm.OLS(df["a"].values, sm.add_constant(df["b"].values)).fit()
        hedge = float(model.params[1])
        spread = df["a"] - hedge * df["b"]
        mean = spread.rolling(finestra).mean()
        std = spread.rolling(finestra).std().replace(0, np.nan)
        z_series = (spread - mean) / std
        z_now = float(z_series.dropna().iloc[-1])
        return {
            "z": z_now,
            "hedge": hedge,
            "spread": float(spread.iloc[-1]),
            "pval": float(pval),
            "pa": float(df["a"].iloc[-1]),
            "pb": float(df["b"].iloc[-1]),
        }
    except Exception:
        return None


def esegui_ciclo():
    w = carica_wallet()
    exchange = ccxt.kraken({"enableRateLimit": True})

    # 1. GESTIONE BTC MULTI-LOTTO (VENDITA TARGET + RIACQUISTO IMMEDIATO)
    prezzo_btc = ottieni_prezzo_btc(exchange)
    if prezzo_btc and prezzo_btc > 0:
        lotti_rimasti = []
        vendite_btc = 0

        for idx_l, lotto in enumerate(w.get("btc_lotti", []), 1):
            p_acq = float(lotto.get("prezzo_acquisto", prezzo_btc))
            qty = float(lotto.get("qty_btc", 0.0))
            costo = float(lotto.get("costo_usd", SIZE_LOTTO_BTC))
            target = float(lotto.get("target_vendita") or max(p_acq + DELTA_TARGET_BTC, p_acq * (1.0 + PCT_TARGET_BTC)))

            if prezzo_btc >= target and qty > 0:
                ricavo_lordo = qty * prezzo_btc
                fee_out = ricavo_lordo * FEE_RATE
                ricavo_netto = ricavo_lordo - fee_out
                utile_netto = ricavo_netto - costo

                w["commissioni_totali"] = round(float(w.get("commissioni_totali", 0.0)) + fee_out, 4)
                w["volume_totale"] = round(float(w.get("volume_totale", 0.0)) + ricavo_lordo, 2)

                if utile_netto > 0:
                    w["profit_vault"] = round(float(w.get("profit_vault", 0.0)) + utile_netto, 4)
                    w["profitto_btc"] = round(float(w.get("profitto_btc", 0.0)) + utile_netto, 4)
                    w["capitale_disponibile"] = round(float(w.get("capitale_disponibile", 0.0)) + costo, 4)
                else:
                    w["capitale_disponibile"] = round(float(w.get("capitale_disponibile", 0.0)) + ricavo_netto, 4)

                w.setdefault("storico_chiusi", []).insert(
                    0,
                    {
                        "data_chiusura": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                        "strumento": f"BTC/USD ({lotto.get('id', f'BTC-{idx_l}')})",
                        "tipo": "BTC Multi-Lotto TP",
                        "prezzo_in": round(p_acq, 2),
                        "prezzo_out": round(prezzo_btc, 2),
                        "utile_netto_usd": round(utile_netto, 2),
                        "destinazione": "Cassaforte Profitti" if utile_netto > 0 else "Capitale",
                    },
                )
                w["storico_chiusi"] = w["storico_chiusi"][:100]
                aggiungi_log(
                    w,
                    f"SELL TP {lotto.get('id', 'BTC')} @ ${prezzo_btc:,.2f} (in ${p_acq:,.2f}) -> Utile +${utile_netto:,.2f} in Cassaforte",
                )
                vendite_btc += 1
            else:
                lotto["target_vendita"] = round(target, 2)
                lotti_rimasti.append(lotto)

        w["btc_lotti"] = lotti_rimasti

        # Riacquisto immediato se ci sono slot liberi (< MAX_LOTTI_BTC)
        while len(w["btc_lotti"]) < MAX_LOTTI_BTC and float(w.get("capitale_disponibile", 0.0)) >= SIZE_LOTTO_BTC:
            fee_in = SIZE_LOTTO_BTC * FEE_RATE
            netto_investito = SIZE_LOTTO_BTC - fee_in
            qty_acq = netto_investito / prezzo_btc
            target_nuovo = max(prezzo_btc + DELTA_TARGET_BTC, prezzo_btc * (1.0 + PCT_TARGET_BTC))
            lotto_id = f"BTC-{datetime.utcnow().strftime('%H%M%S')}-{len(w['btc_lotti']) + 1}"

            w["capitale_disponibile"] = round(float(w["capitale_disponibile"]) - SIZE_LOTTO_BTC, 4)
            w["commissioni_totali"] = round(float(w.get("commissioni_totali", 0.0)) + fee_in, 4)
            w["volume_totale"] = round(float(w.get("volume_totale", 0.0)) + SIZE_LOTTO_BTC, 2)

            w["btc_lotti"].append(
                {
                    "id": lotto_id,
                    "data_acquisto": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                    "prezzo_acquisto": round(prezzo_btc, 2),
                    "qty_btc": round(qty_acq, 8),
                    "costo_usd": round(SIZE_LOTTO_BTC, 2),
                    "target_vendita": round(target_nuovo, 2),
                }
            )
            aggiungi_log(
                w,
                f"BUY {lotto_id}: ${SIZE_LOTTO_BTC:,.0f} BTC @ ${prezzo_btc:,.2f} (Target vendita: ${target_nuovo:,.2f})",
            )

    # 2. GESTIONE USCITE PAIRS TRADING APERTE
    nuove_aperte = []
    coppie_gia_aperte = set()

    for pos in w.get("posizioni_aperte", []):
        sa = pos.get("asset_a", "")
        sb = pos.get("asset_b", "")
        mkt = pos.get("mercato", "crypto")
        direz = pos.get("direzione", "LONG_SPREAD")
        alloc = float(pos.get("allocazione", SIZE_POSIZIONE_PAIRS))
        z_in = float(pos.get("z_ingresso", SOGLIA_Z_IN))

        dati = analizza_coppia_crypto(exchange, sa, sb) if mkt == "crypto" else analizza_coppia_yahoo(sa, sb)
        if dati is None:
            nuove_aperte.append(pos)
            coppie_gia_aperte.add((sa, sb))
            continue

        z_curr = float(dati["z"])
        chiudi = False
        motivo = ""

        if direz == "LONG_SPREAD":
            if z_curr >= -SOGLIA_Z_OUT:
                chiudi, motivo = True, "Take Profit Mean-Reversion"
            elif z_curr <= -STOP_LOSS_Z:
                chiudi, motivo = True, "Stop-Loss Protezione"
        else:
            if z_curr <= SOGLIA_Z_OUT:
                chiudi, motivo = True, "Take Profit Mean-Reversion"
            elif z_curr >= STOP_LOSS_Z:
                chiudi, motivo = True, "Stop-Loss Protezione"

        if chiudi:
            delta_z = (z_curr - z_in) if direz == "LONG_SPREAD" else (z_in - z_curr)
            pnl_lordo = alloc * 0.018 * delta_z
            fee_out = alloc * FEE_RATE
            utile_netto = pnl_lordo - fee_out

            w["commissioni_totali"] = round(float(w.get("commissioni_totali", 0.0)) + fee_out, 4)
            w["volume_totale"] = round(float(w.get("volume_totale", 0.0)) + alloc, 2)

            if utile_netto > 0:
                w["profit_vault"] = round(float(w.get("profit_vault", 0.0)) + utile_netto, 4)
                w["capitale_disponibile"] = round(float(w.get("capitale_disponibile", 0.0)) + alloc, 4)
            else:
                w["capitale_disponibile"] = round(max(0.0, float(w.get("capitale_disponibile", 0.0)) + alloc + utile_netto), 4)

            w.setdefault("storico_chiusi", []).insert(
                0,
                {
                    "data_chiusura": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                    "strumento": f"{sa} / {sb}",
                    "tipo": f"Pairs {motivo}",
                    "prezzo_in": round(z_in, 2),
                    "prezzo_out": round(z_curr, 2),
                    "utile_netto_usd": round(utile_netto, 2),
                    "destinazione": "Cassaforte Profitti" if utile_netto > 0 else "Capitale",
                },
            )
            w["storico_chiusi"] = w["storico_chiusi"][:100]
            aggiungi_log(
                w,
                f"CLOSE PAIRS {sa}/{sb} ({motivo}): Z {z_in:+.2f} -> {z_curr:+.2f} | Utile: {utile_netto:+.2f}$",
            )
        else:
            pos["z_attuale"] = round(z_curr, 2)
            nuove_aperte.append(pos)
            coppie_gia_aperte.add((sa, sb))

    w["posizioni_aperte"] = nuove_aperte

    # 3. APERTURA NUOVE POSIZIONI PAIRS TRADING (|Z| >= 1.15)
    lista_scan = []
    for c in w.get("coppie_custom", []):
        lista_scan.append((c["asset_a"], c["asset_b"], c.get("mercato", "crypto"), float(c.get("soglia", SOGLIA_Z_IN))))
    for sa, sb, _ in COPPIE_CRYPTO:
        lista_scan.append((sa, sb, "crypto", SOGLIA_Z_IN))
    for sa, sb, _ in COPPIE_TRADIZIONALI:
        lista_scan.append((sa, sb, "yahoo", SOGLIA_Z_IN))

    for sa, sb, mkt, soglia in lista_scan:
        if len(w["posizioni_aperte"]) >= MAX_POSIZIONI_PAIRS:
            break
        if float(w.get("capitale_disponibile", 0.0)) < SIZE_POSIZIONE_PAIRS:
            break
        if (sa, sb) in coppie_gia_aperte:
            continue

        dati = analizza_coppia_crypto(exchange, sa, sb) if mkt == "crypto" else analizza_coppia_yahoo(sa, sb)
        if dati is None:
            continue

        z_now = float(dati["z"])
        if abs(z_now) >= soglia and abs(z_now) < STOP_LOSS_Z:
            direz = "LONG_SPREAD" if z_now <= -soglia else "SHORT_SPREAD"
            fee_in = SIZE_POSIZIONE_PAIRS * FEE_RATE
            w["capitale_disponibile"] = round(float(w["capitale_disponibile"]) - SIZE_POSIZIONE_PAIRS, 4)
            w["commissioni_totali"] = round(float(w.get("commissioni_totali", 0.0)) + fee_in, 4)
            w["volume_totale"] = round(float(w.get("volume_totale", 0.0)) + SIZE_POSIZIONE_PAIRS, 2)

            nuova_pos = {
                "id": f"PAIR-{datetime.utcnow().strftime('%H%M%S')}-{len(w['posizioni_aperte']) + 1}",
                "coppia": f"{sa} / {sb}",
                "asset_a": sa,
                "asset_b": sb,
                "mercato": mkt,
                "direzione": direz,
                "allocazione": SIZE_POSIZIONE_PAIRS,
                "z_ingresso": round(z_now, 2),
                "z_attuale": round(z_now, 2),
                "hedge": round(float(dati["hedge"]), 4),
                "spread_ingresso": round(float(dati["spread"]), 6),
                "data_apertura": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
            }
            w["posizioni_aperte"].append(nuova_pos)
            coppie_gia_aperte.add((sa, sb))
            aggiungi_log(
                w,
                f"OPEN PAIRS {sa}/{sb} [{direz}] @ Z={z_now:+.2f} | Allocazione: ${SIZE_POSIZIONE_PAIRS:.0f}",
            )

    # 4. REGISTRAZIONE SNAPSHOT EQUITY
    val_btc = sum(float(l.get("costo_usd", 0.0)) for l in w.get("btc_lotti", []))
    val_pairs = sum(float(p.get("allocazione", 0.0)) for p in w.get("posizioni_aperte", []))
    eq_tot = round(float(w.get("capitale_disponibile", 0.0)) + float(w.get("profit_vault", 0.0)) + val_btc + val_pairs, 2)
    w.setdefault("storico_equity", []).append(
        {
            "timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
            "equity": eq_tot,
            "vault": round(float(w.get("profit_vault", 0.0)), 2),
        }
    )
    w["storico_equity"] = w["storico_equity"][-500:]

    salva_wallet(w)
    return w


if __name__ == "__main__":
    esegui_ciclo()
