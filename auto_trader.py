import json
import os
from datetime import datetime
import ccxt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import yfinance as yf

WALLET_FILE = "paper_wallet.json"

TARGET_BTC_DELTA_USD = 1000.0
TARGET_BTC_PCT = 0.009
LOTTO_BTC_USD = 1000.0
MAX_LOTTI_BTC = 5
FEE_RATE = 0.001

Z_ENTRY_RAPIDO = 1.15
Z_EXIT_RAPIDO = 0.15
Z_STOP_LOSS = 3.20
MAX_POS_PAIRS = 8
ALLOC_PAIRS_PCT = 0.12

COPPIE_DEFAULT = [
    ("BTC/USDT", "ETH/USDT", "crypto"),
    ("SOL/USDT", "AVAX/USDT", "crypto"),
    ("SOL/USDT", "NEAR/USDT", "crypto"),
    ("AVAX/USDT", "DOT/USDT", "crypto"),
    ("LINK/USDT", "DOT/USDT", "crypto"),
    ("LINK/USDT", "UNI/USDT", "crypto"),
    ("ADA/USDT", "XRP/USDT", "crypto"),
    ("ETH/USDT", "SOL/USDT", "crypto"),
    ("LTC/USDT", "BCH/USDT", "crypto"),
    ("ATOM/USDT", "NEAR/USDT", "crypto"),
    ("ARB/USDT", "OP/USDT", "crypto"),
    ("APT/USDT", "SUI/USDT", "crypto"),
    ("AAVE/USDT", "UNI/USDT", "crypto"),
    ("DOGE/USDT", "SHIB/USDT", "crypto"),
    ("EURUSD=X", "GBPUSD=X", "yahoo"),
    ("AUDUSD=X", "NZDUSD=X", "yahoo"),
    ("USDCAD=X", "USDCHF=X", "yahoo"),
    ("KO", "PEP", "yahoo"),
    ("XOM", "CVX", "yahoo"),
    ("V", "MA", "yahoo"),
    ("JPM", "BAC", "yahoo"),
    ("HD", "LOW", "yahoo"),
    ("PG", "CL", "yahoo"),
    ("CL=F", "BZ=F", "yahoo"),
    ("GC=F", "SI=F", "yahoo"),
    ("MSFT", "AAPL", "yahoo"),
    ("NVDA", "AMD", "yahoo"),
]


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
        # Normalizzazione backward-compatible per vecchi lotti salvati in paper_wallet.json
        for l in data.get("btc_lotti", []):
            p_in = float(l.get("prezzo_acquisto", l.get("entry_price", 0.0)))
            if p_in > 0:
                l["prezzo_acquisto"] = p_in
                if "target" not in l:
                    l["target"] = round(min(p_in + TARGET_BTC_DELTA_USD, p_in * (1.0 + TARGET_BTC_PCT)), 2)
                if "costo_usd" not in l:
                    l["costo_usd"] = round(float(l.get("qty_btc", 0.0)) * p_in, 2)
                if "qty_btc" not in l and l["costo_usd"] > 0:
                    l["qty_btc"] = round(l["costo_usd"] / p_in, 8)
        return data
    except Exception:
        return default_w


def salva_wallet(wallet):
    wallet["log"] = wallet.get("log", [])[-60:]
    wallet["storico_chiusi"] = wallet.get("storico_chiusi", [])[-120:]
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(wallet, f, indent=2, ensure_ascii=False)


def aggiungi_log(wallet, testo):
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    wallet.setdefault("log", []).append(f"[{ts}] {testo}")


def get_exchange():
    for ex_cls in [ccxt.kraken, ccxt.coinbase, ccxt.bitstamp]:
        try:
            ex = ex_cls({"enableRateLimit": True})
            ex.load_markets()
            return ex
        except Exception:
            continue
    return None


def mappa_simbolo_exchange(ex, sym):
    if ex is None:
        return None
    candidati = [sym, sym.replace("/USDT", "/USD"), sym.replace("/USD", "/USDT")]
    for c in candidati:
        if c in ex.markets:
            return c
    return None


def get_prezzo_btc(ex):
    if ex is not None:
        for s in ["BTC/USD", "BTC/USDT"]:
            if s in ex.markets:
                try:
                    t = ex.fetch_ticker(s)
                    if t and t.get("last"):
                        return float(t["last"])
                except Exception:
                    pass
    try:
        df = yf.download("BTC-USD", period="2d", interval="15m", progress=False)
        if df is not None and not df.empty:
            c = df["Close"].iloc[:, 0] if isinstance(df["Close"], pd.DataFrame) else df["Close"]
            return float(c.dropna().iloc[-1])
    except Exception:
        pass
    return None


def fetch_serie_coppia(ex, sa, sb, mercato):
    if mercato == "crypto" and ex is not None:
        ma = mappa_simbolo_exchange(ex, sa)
        mb = mappa_simbolo_exchange(ex, sb)
        if ma and mb:
            try:
                oa = ex.fetch_ohlcv(ma, timeframe="15m", limit=60)
                ob = ex.fetch_ohlcv(mb, timeframe="15m", limit=60)
                if len(oa) >= 35 and len(ob) >= 35:
                    s1 = pd.Series([x[4] for x in oa], dtype=float)
                    s2 = pd.Series([x[4] for x in ob], dtype=float)
                    n = min(len(s1), len(s2))
                    return s1.iloc[-n:].reset_index(drop=True), s2.iloc[-n:].reset_index(drop=True)
            except Exception:
                pass
    ya = sa.replace("/USDT", "-USD").replace("/USD", "-USD") if mercato == "crypto" else sa
    yb = sb.replace("/USDT", "-USD").replace("/USD", "-USD") if mercato == "crypto" else sb
    try:
        dfa = yf.download(ya, period="5d", interval="15m", progress=False)
        dfb = yf.download(yb, period="5d", interval="15m", progress=False)
        if dfa is not None and dfb is not None and not dfa.empty and not dfb.empty:
            ca = dfa["Close"].iloc[:, 0] if isinstance(dfa["Close"], pd.DataFrame) else dfa["Close"]
            cb = dfb["Close"].iloc[:, 0] if isinstance(dfb["Close"], pd.DataFrame) else dfb["Close"]
            df = pd.DataFrame({"a": ca, "b": cb}).dropna()
            if len(df) >= 35:
                return df["a"].iloc[-60:].reset_index(drop=True), df["b"].iloc[-60:].reset_index(drop=True)
    except Exception:
        pass
    return None, None


def esegui_ciclo():
    wallet = carica_wallet()
    ex = get_exchange()

    # 1. BTC MULTI-LOTTO SCALPER DINAMICO (Vendita +1000$ / +0,9% & Riacquisto)
    prezzo_btc = get_prezzo_btc(ex)
    if prezzo_btc and prezzo_btc > 0:
        lotti_rimasti = []
        venduti_ora = 0
        for lotto in wallet.get("btc_lotti", []):
            p_in = float(lotto.get("prezzo_acquisto", lotto.get("entry_price", prezzo_btc)))
            target = float(lotto.get("target", min(p_in + TARGET_BTC_DELTA_USD, p_in * (1.0 + TARGET_BTC_PCT))))
            qty = float(lotto.get("qty_btc", LOTTO_BTC_USD / p_in))
            costo = float(lotto.get("costo_usd", qty * p_in))

            if prezzo_btc >= target:
                ricavo_lordo = qty * prezzo_btc
                fee_sell = ricavo_lordo * FEE_RATE
                utile_netto = ricavo_lordo - costo - fee_sell

                wallet["commissioni_totali"] = round(wallet.get("commissioni_totali", 0.0) + fee_sell, 4)
                wallet["volume_totale"] = round(wallet.get("volume_totale", 0.0) + ricavo_lordo, 2)

                if utile_netto > 0:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + costo, 2)
                    wallet["profit_vault"] = round(wallet.get("profit_vault", 0.0) + utile_netto, 2)
                    wallet["profitto_btc"] = round(wallet.get("profitto_btc", 0.0) + utile_netto, 2)
                else:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + ricavo_lordo - fee_sell, 2)

                wallet.setdefault("storico_chiusi", []).append(
                    {
                        "data_chiusura": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                        "strategia": "BTC Scalper Lotto",
                        "asset": "BTC/USD",
                        "prezzo_in": round(p_in, 2),
                        "prezzo_out": round(prezzo_btc, 2),
                        "utile_netto_usd": round(utile_netto, 2),
                        "destinazione": "Cassaforte Profitti",
                    }
                )
                aggiungi_log(
                    wallet,
                    f"SELL BTC Lotto @ ${prezzo_btc:,.2f} (in ${p_in:,.2f}) -> Utile +${utile_netto:,.2f} in Cassaforte!",
                )
                venduti_ora += 1
            else:
                lotto["prezzo_acquisto"] = round(p_in, 2)
                lotto["target"] = round(target, 2)
                lotto["prezzo_attuale"] = round(prezzo_btc, 2)
                lotto["pnl_latente_usd"] = round((qty * prezzo_btc) - costo, 2)
                lotti_rimasti.append(lotto)

        wallet["btc_lotti"] = lotti_rimasti

        # Riacquisto immediato / apertura lotti fino a MAX_LOTTI_BTC
        while len(wallet["btc_lotti"]) < MAX_LOTTI_BTC and wallet["capitale_disponibile"] >= (LOTTO_BTC_USD * 1.01):
            fee_buy = LOTTO_BTC_USD * FEE_RATE
            qty_buy = (LOTTO_BTC_USD - fee_buy) / prezzo_btc
            target_sell = min(prezzo_btc + TARGET_BTC_DELTA_USD, prezzo_btc * (1.0 + TARGET_BTC_PCT))

            wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] - LOTTO_BTC_USD, 2)
            wallet["commissioni_totali"] = round(wallet.get("commissioni_totali", 0.0) + fee_buy, 4)
            wallet["volume_totale"] = round(wallet.get("volume_totale", 0.0) + LOTTO_BTC_USD, 2)

            nuovo_lotto = {
                "id": f"BTC-{datetime.utcnow().strftime('%H%M%S')}-{len(wallet['btc_lotti'])+1}",
                "data_acquisto": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                "costo_usd": LOTTO_BTC_USD,
                "qty_btc": round(qty_buy, 8),
                "prezzo_acquisto": round(prezzo_btc, 2),
                "target": round(target_sell, 2),
                "prezzo_attuale": round(prezzo_btc, 2),
                "pnl_latente_usd": round(-fee_buy, 2),
            }
            wallet["btc_lotti"].append(nuovo_lotto)
            aggiungi_log(
                wallet,
                f"BUY BTC Lotto ${LOTTO_BTC_USD:,.0f} @ ${prezzo_btc:,.2f} -> Target Sell ${target_sell:,.2f}",
            )

    # 2. PAIRS TRADING BUY/SELL AD ALTA ROTAZIONE (|Z| >= 1.15 -> |Z| <= 0.15)
    lista_coppie = list(COPPIE_DEFAULT)
    esistenti = {(a, b) for a, b, _ in lista_coppie}
    for cc in wallet.get("coppie_custom", []):
        ca, cb = cc.get("asset_a"), cc.get("asset_b")
        if ca and cb and (ca, cb) not in esistenti:
            lista_coppie.append((ca, cb, cc.get("mercato", "crypto")))
            esistenti.add((ca, cb))

    z_cache = {}
    for sa, sb, mkt in lista_coppie:
        s1, s2 = fetch_serie_coppia(ex, sa, sb, mkt)
        if s1 is not None and s2 is not None:
            try:
                model = sm.OLS(s1.values, sm.add_constant(s2.values)).fit()
                hedge = float(model.params[1])
                spread = s1 - hedge * s2
                std_val = float(spread.rolling(25).std().iloc[-1])
                if std_val > 0:
                    mean_val = float(spread.rolling(25).mean().iloc[-1])
                    z_now = float((spread.iloc[-1] - mean_val) / std_val)
                    z_cache[(sa, sb)] = {
                        "z": z_now,
                        "pa": float(s1.iloc[-1]),
                        "pb": float(s2.iloc[-1]),
                        "hedge": hedge,
                        "mkt": mkt,
                    }
            except Exception:
                continue

    # Chiusura posizioni pairs trading al target Z <= 0.15 o Stop-Loss Z >= 3.20
    pos_rimaste = []
    coppie_in_corso = set()
    for pos in wallet.get("posizioni_aperte", []):
        sa = pos.get("asset_a", "")
        sb = pos.get("asset_b", "")
        direzione = pos.get("direzione", "LONG_SPREAD")
        alloc = float(pos.get("allocazione", 800.0))
        z_in = float(pos.get("z_ingresso", 1.15))

        info_now = z_cache.get((sa, sb))
        if info_now is None:
            pos_rimaste.append(pos)
            coppie_in_corso.add((sa, sb))
            continue

        z_now = info_now["z"]
        chiudi = False
        motivo = ""
        if direzione == "LONG_SPREAD" and z_now >= -Z_EXIT_RAPIDO:
            chiudi, motivo = True, "Take Profit Raggiunto"
        elif direzione == "SHORT_SPREAD" and z_now <= Z_EXIT_RAPIDO:
            chiudi, motivo = True, "Take Profit Raggiunto"
        elif abs(z_now) >= Z_STOP_LOSS:
            chiudi, motivo = True, "Stop-Loss Protezione"

        if chiudi:
            delta_z = (z_now - z_in) if direzione == "LONG_SPREAD" else (z_in - z_now)
            fee_out = alloc * FEE_RATE
            pnl_netto = (alloc * 0.024 * delta_z) - fee_out

            wallet["commissioni_totali"] = round(wallet.get("commissioni_totali", 0.0) + fee_out, 4)
            wallet["volume_totale"] = round(wallet.get("volume_totale", 0.0) + alloc, 2)

            if pnl_netto > 0:
                wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + alloc, 2)
                wallet["profit_vault"] = round(wallet.get("profit_vault", 0.0) + pnl_netto, 2)
            else:
                wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + alloc + pnl_netto, 2)

            wallet.setdefault("storico_chiusi", []).append(
                {
                    "data_chiusura": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                    "strategia": f"Pairs ({motivo})",
                    "asset": f"{sa} / {sb}",
                    "prezzo_in": round(z_in, 2),
                    "prezzo_out": round(z_now, 2),
                    "utile_netto_usd": round(pnl_netto, 2),
                    "destinazione": "Cassaforte Profitti" if pnl_netto > 0 else "Capitale",
                }
            )
            aggiungi_log(
                wallet,
                f"SELL Pairs {sa}/{sb} ({motivo}, Z: {z_in:+.2f}->{z_now:+.2f}) -> PnL {pnl_netto:+.2f}$",
            )
        else:
            delta_z = (z_now - z_in) if direzione == "LONG_SPREAD" else (z_in - z_now)
            pos["z_attuale"] = round(z_now, 2)
            pos["pnl_latente_usd"] = round(alloc * 0.024 * delta_z, 2)
            pos_rimaste.append(pos)
            coppie_in_corso.add((sa, sb))

    wallet["posizioni_aperte"] = pos_rimaste

    # Apertura nuove posizioni pairs trading se |Z| >= 1.15
    candidati_entry = sorted(
        [(k, v) for k, v in z_cache.items() if k not in coppie_in_corso and Z_ENTRY_RAPIDO <= abs(v["z"]) < Z_STOP_LOSS],
        key=lambda x: abs(x[1]["z"]),
        reverse=True,
    )

    for (sa, sb), info in candidati_entry:
        if len(wallet["posizioni_aperte"]) >= MAX_POS_PAIRS:
            break
        alloc = round(min(max(wallet["capitale_disponibile"] * ALLOC_PAIRS_PCT, 500.0), 1200.0), 2)
        if wallet["capitale_disponibile"] < alloc + 50.0:
            break

        fee_in = alloc * FEE_RATE
        direzione = "LONG_SPREAD" if info["z"] <= -Z_ENTRY_RAPIDO else "SHORT_SPREAD"

        wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] - alloc - fee_in, 2)
        wallet["commissioni_totali"] = round(wallet.get("commissioni_totali", 0.0) + fee_in, 4)
        wallet["volume_totale"] = round(wallet.get("volume_totale", 0.0) + alloc, 2)

        wallet["posizioni_aperte"].append(
            {
                "data_apertura": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                "asset_a": sa,
                "asset_b": sb,
                "mercato": info["mkt"],
                "direzione": direzione,
                "allocazione": alloc,
                "z_ingresso": round(info["z"], 2),
                "z_attuale": round(info["z"], 2),
                "pnl_latente_usd": round(-fee_in, 2),
            }
        )
        aggiungi_log(
            wallet,
            f"BUY Pairs {direzione} {sa}/{sb} @ Z={info['z']:+.2f} (Allocazione ${alloc:,.0f})",
        )

    # Aggiorna storico equity
    val_btc = sum(float(l.get("costo_usd", 0.0)) for l in wallet.get("btc_lotti", []))
    val_pairs = sum(float(p.get("allocazione", 0.0)) for p in wallet.get("posizioni_aperte", []))
    eq_tot = round(wallet["capitale_disponibile"] + wallet.get("profit_vault", 0.0) + val_btc + val_pairs, 2)
    wallet.setdefault("storico_equity", []).append(
        {"ts": datetime.utcnow().strftime("%Y-%m-%d %H:%M"), "equity": eq_tot}
    )
    wallet["storico_equity"] = wallet["storico_equity"][-200:]

    salva_wallet(wallet)
    return wallet


if __name__ == "__main__":
    esegui_ciclo()
