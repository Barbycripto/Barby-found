import json
import os
from datetime import datetime, timezone
import ccxt
import yfinance as yf
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"

# 1. 32 Coppie Cripto 24/7 (Bybit Spot)
COPPIE_CRYPTO = [
    ("BTC/USDT", "ETH/USDT"), ("BTC/USDT", "SOL/USDT"), ("BTC/USDT", "AVAX/USDT"), ("BTC/USDT", "ADA/USDT"),
    ("ETH/USDT", "SOL/USDT"), ("ETH/USDT", "AVAX/USDT"), ("ETH/USDT", "DOT/USDT"), ("ETH/USDT", "ADA/USDT"),
    ("SOL/USDT", "AVAX/USDT"), ("SOL/USDT", "NEAR/USDT"), ("SOL/USDT", "SUI/USDT"), ("AVAX/USDT", "NEAR/USDT"),
    ("AVAX/USDT", "DOT/USDT"), ("ADA/USDT", "XRP/USDT"), ("ADA/USDT", "DOT/USDT"), ("XRP/USDT", "XLM/USDT"),
    ("LINK/USDT", "DOT/USDT"), ("LINK/USDT", "UNI/USDT"), ("LINK/USDT", "AAVE/USDT"), ("UNI/USDT", "AAVE/USDT"),
    ("ARB/USDT", "OP/USDT"), ("ARB/USDT", "POL/USDT"), ("OP/USDT", "POL/USDT"), ("ARB/USDT", "ETH/USDT"),
    ("RENDER/USDT", "FET/USDT"), ("NEAR/USDT", "FET/USDT"), ("DOGE/USDT", "SHIB/USDT"), ("LTC/USDT", "BCH/USDT"),
    ("INJ/USDT", "SEI/USDT"), ("TIA/USDT", "APT/USDT"), ("ATOM/USDT", "ALGO/USDT"), ("FIL/USDT", "HBAR/USDT")
]

# 2. 32 Coppie Valute Forex (Yahoo Finance)
COPPIE_FOREX = [
    ("EURUSD=X", "GBPUSD=X"), ("AUDUSD=X", "NZDUSD=X"), ("USDCHF=X", "EURUSD=X"), ("USDJPY=X", "EURJPY=X"),
    ("GBPJPY=X", "EURJPY=X"), ("USDCAD=X", "AUDUSD=X"), ("EURGBP=X", "EURCHF=X"), ("AUDJPY=X", "NZDJPY=X"),
    ("CADJPY=X", "USDJPY=X"), ("CHFJPY=X", "EURJPY=X"), ("EURAUD=X", "GBPAUD=X"), ("EURNZD=X", "GBPNZD=X"),
    ("EURCAD=X", "GBPCAD=X"), ("AUDCAD=X", "NZDCAD=X"), ("AUDCHF=X", "NZDCHF=X"), ("CADCHF=X", "USDCHF=X"),
    ("USDSEK=X", "USDNOK=X"), ("EURSEK=X", "EURNOK=X"), ("USDSGD=X", "EURUSD=X"), ("USDMXN=X", "USDCAD=X"),
    ("GBPCHF=X", "USDCHF=X"), ("GBPJPY=X", "USDJPY=X"), ("AUDUSD=X", "EURUSD=X"), ("NZDUSD=X", "GBPUSD=X"),
    ("EURJPY=X", "AUDJPY=X"), ("GBPUSD=X", "USDCAD=X"), ("EURUSD=X", "USDJPY=X"), ("AUDNZD=X", "EURGBP=X"),
    ("USDHKD=X", "USDSGD=X"), ("EURPLN=X", "EURHUF=X"), ("USDZAR=X", "USDMXN=X"), ("GBPUSD=X", "AUDUSD=X")
]

# 3. 16 Coppie Materie Prime / Commodities (Yahoo Finance Futures)
COPPIE_COMMODITIES = [
    ("GC=F", "SI=F"), ("GC=F", "PL=F"), ("SI=F", "PL=F"), ("PL=F", "PA=F"),
    ("GC=F", "HG=F"), ("CL=F", "BZ=F"), ("CL=F", "RB=F"), ("BZ=F", "NG=F"),
    ("ZW=F", "ZC=F"), ("ZC=F", "ZS=F"), ("ZW=F", "ZS=F"), ("KC=F", "SB=F"),
    ("KC=F", "CC=F"), ("SB=F", "CT=F"), ("HG=F", "SI=F"), ("CL=F", "NG=F")
]

TIMEFRAME = "15m"
FINESTRA = 48
SOGLIA_INGRESSO = 1.75
SOGLIA_USCITA = 0.15
STOP_LOSS_Z = 3.2
RANGE_LIMITE = 0.0015
COMMISSIONE = 0.0010
ALLOCAZIONE_TRADE = 0.30
MAX_POSIZIONI = 3
VOLUME_MINIMO_CRYPTO = 10_000_000


def carica_wallet():
    if os.path.exists(WALLET_FILE):
        with open(WALLET_FILE, "r") as f:
            return json.load(f)
    return {
        "capitale_iniziale": 10000.0,
        "liquidita": 10000.0,
        "ordini_pendenti": [],
        "posizioni_aperte": [],
        "storico_chiusi": [],
        "log": [],
        "ultimo_aggiornamento": ""
    }


def salva_wallet(wallet):
    wallet["ultimo_aggiornamento"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with open(WALLET_FILE, "w") as f:
        json.dump(wallet, f, indent=2)


def aggiungi_log(wallet, msg):
    ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
    wallet["log"].insert(0, f"[{ts}] {msg}")
    wallet["log"] = wallet["log"][:60]


def esegui_ciclo():
    wallet = carica_wallet()
    exchange = ccxt.bybit({"enableRateLimit": True})

    try:
        tickers_crypto = exchange.fetch_tickers()
    except Exception:
        tickers_crypto = {}

    cache_dati = {}

    def get_dati(simbolo, tipo):
        chiave = f"{tipo}:{simbolo}"
        if chiave in cache_dati:
            return cache_dati[chiave]
        try:
            if tipo == "CRYPTO":
                raw = exchange.fetch_ohlcv(simbolo, timeframe=TIMEFRAME, limit=FINESTRA + 20)
                df = pd.DataFrame(raw, columns=["ts", "o", "h", "l", "c", "v"])
            else:
                yf_df = yf.download(simbolo, period="5d", interval="15m", progress=False)
                if yf_df.empty:
                    return None
                if isinstance(yf_df.columns, pd.MultiIndex):
                    yf_df.columns = yf_df.columns.get_level_values(0)
                df = pd.DataFrame({
                    "o": yf_df["Open"].values,
                    "h": yf_df["High"].values,
                    "l": yf_df["Low"].values,
                    "c": yf_df["Close"].values
                }).dropna()
            if len(df) >= FINESTRA + 5:
                cache_dati[chiave] = df
                return df
        except Exception:
            pass
        return None

    # 1. Controlla Ordini Limite pendenti
    nuovi_pendenti = []
    for ordine in wallet["ordini_pendenti"]:
        tipo = ordine.get("mercato", "CRYPTO")
        df_a = get_dati(ordine["simbolo_a"], tipo)
        df_b = get_dati(ordine["simbolo_b"], tipo)
        if df_a is not None and df_b is not None:
            min_a, max_a = df_a["l"].iloc[-2:].min(), df_a["h"].iloc[-2:].max()
            min_b, max_b = df_b["l"].iloc[-2:].min(), df_b["h"].iloc[-2:].max()
            es_a = (min_a <= ordine["prezzo_limite_a"]) if ordine["lato_a"] == "BUY" else (max_a >= ordine["prezzo_limite_a"])
            es_b = (min_b <= ordine["prezzo_limite_b"]) if ordine["lato_b"] == "BUY" else (max_b >= ordine["prezzo_limite_b"])

            if es_a and es_b:
                costo_tot = ordine["valore_usd"] * 2
                comm = costo_tot * COMMISSIONE
                if wallet["liquidita"] >= (costo_tot + comm):
                    wallet["liquidita"] -= (costo_tot + comm)
                    ordine["commissioni_pagate"] = comm
                    ordine["data_apertura"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
                    wallet["posizioni_aperte"].append(ordine)
                    aggiungi_log(wallet, f"✅ ESEGUITO [{tipo}] {ordine['coppia']} ({ordine['direzione']})")
                    continue
        aggiungi_log(wallet, f"⌛ Ordine Limite scaduto fuori range: {ordine['coppia']}")

    wallet["ordini_pendenti"] = nuovi_pendenti

    # 2. Controlla chiusura Posizioni Aperte
    ancora_aperte = []
    for pos in wallet["posizioni_aperte"]:
        tipo = pos.get("mercato", "CRYPTO")
        df_a = get_dati(pos["simbolo_a"], tipo)
        df_b = get_dati(pos["simbolo_b"], tipo)
        if df_a is None or df_b is None:
            ancora_aperte.append(pos)
            continue

        norm_a = (df_a["c"] / df_a["c"].iloc[0]) * 100
        norm_b = (df_b["c"] / df_b["c"].iloc[0]) * 100
        spread = norm_a - norm_b
        std_val = spread.rolling(FINESTRA).std().iloc[-1]
        if std_val == 0 or pd.isna(std_val):
            ancora_aperte.append(pos)
            continue
        z = (spread.iloc[-1] - spread.rolling(FINESTRA).mean().iloc[-1]) / std_val

        pa, pb = float(df_a["c"].iloc[-1]), float(df_b["c"].iloc[-1])
        chiudi, motivo = False, ""
        if abs(z) >= STOP_LOSS_Z:
            chiudi, motivo = True, f"STOP-LOSS (Z={z:.2f})"
        elif pos["direzione"] == "SHORT_SPREAD" and z <= SOGLIA_USCITA:
            chiudi, motivo = True, f"PROFITTO (Z={z:.2f})"
        elif pos["direzione"] == "LONG_SPREAD" and z >= -SOGLIA_USCITA:
            chiudi, motivo = True, f"PROFITTO (Z={z:.2f})"

        if chiudi:
            pnl_a = (pa - pos["prezzo_limite_a"]) * pos["qty_a"] if pos["lato_a"] == "BUY" else (pos["prezzo_limite_a"] - pa) * pos["qty_a"]
            pnl_b = (pb - pos["prezzo_limite_b"]) * pos["qty_b"] if pos["lato_b"] == "BUY" else (pos["prezzo_limite_b"] - pb) * pos["qty_b"]
            comm_uscita = (pos["valore_usd"] * 2) * COMMISSIONE
            pnl_netto = pnl_a + pnl_b - comm_uscita - pos.get("commissioni_pagate", 0)

            wallet["liquidita"] += (pos["valore_usd"] * 2) + pnl_netto
            wallet["storico_chiusi"].insert(0, {
                "Mercato": tipo,
                "Coppia": pos["coppia"],
                "Direzione": pos["direzione"],
                "Motivo": motivo,
                "PnL Netto ($)": round(pnl_netto, 2),
                "Rendimento %": round((pnl_netto / (pos["valore_usd"] * 2)) * 100, 2),
                "Chiusura": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
            })
            aggiungi_log(wallet, f"💰 CHIUSO [{tipo}] {pos['coppia']} [{motivo}]: {pnl_netto:+.2f}$")
        else:
            ancora_aperte.append(pos)

    wallet["posizioni_aperte"] = ancora_aperte

    # 3. Scansione delle 80 coppie (32 Crypto + 32 Forex + 16 Commodities)
    tutte_coppie = (
        [("CRYPTO", a, b) for a, b in COPPIE_CRYPTO] +
        [("FOREX", a, b) for a, b in COPPIE_FOREX] +
        [("COMMODITY", a, b) for a, b in COPPIE_COMMODITIES]
    )

    coppie_attive = {p["coppia"] for p in wallet["posizioni_aperte"]}
    cointegrate_trovate = 0
    nuovi_ordini = 0

    for tipo, sym_a, sym_b in tutte_coppie:
        if len(wallet["posizioni_aperte"]) + len(wallet["ordini_pendenti"]) >= MAX_POSIZIONI:
            break

        nome_coppia = f"{sym_a} vs {sym_b}"
        if nome_coppia in coppie_attive:
            continue

        if tipo == "CRYPTO":
            if sym_a not in tickers_crypto or sym_b not in tickers_crypto:
                continue
            vol_a = float(tickers_crypto[sym_a].get("quoteVolume") or 0)
            vol_b = float(tickers_crypto[sym_b].get("quoteVolume") or 0)
            if vol_a < VOLUME_MINIMO_CRYPTO or vol_b < VOLUME_MINIMO_CRYPTO:
                continue

        df_a = get_dati(sym_a, tipo)
        df_b = get_dati(sym_b, tipo)
        if df_a is None or df_b is None:
            continue

        min_len = min(len(df_a), len(df_b))
        if min_len < FINESTRA + 5:
            continue

        sa = df_a["c"].iloc[-min_len:].reset_index(drop=True)
        sb = df_b["c"].iloc[-min_len:].reset_index(drop=True)

        try:
            _, p_val, _ = coint(sa, sb)
            if pd.isna(p_val) or p_val >= 0.05:
                continue

            cointegrate_trovate += 1
            norm_a = (sa / sa.iloc[0]) * 100
            norm_b = (sb / sb.iloc[0]) * 100
            spread = norm_a - norm_b
            std_val = spread.rolling(FINESTRA).std().iloc[-1]
            if std_val == 0 or pd.isna(std_val):
                continue
            z = (spread.iloc[-1] - spread.rolling(FINESTRA).mean().iloc[-1]) / std_val

            pa, pb = float(sa.iloc[-1]), float(sb.iloc[-1])
            valore_gamba = (wallet["capitale_iniziale"] * ALLOCAZIONE_TRADE) / 2
            if wallet["liquidita"] < (valore_gamba * 2.05):
                break

            if z > SOGLIA_INGRESSO:
                lim_a = round(pa * (1 + RANGE_LIMITE), 5)
                lim_b = round(pb * (1 - RANGE_LIMITE), 5)
                wallet["ordini_pendenti"].append({
                    "mercato": tipo,
                    "coppia": nome_coppia,
                    "direzione": "SHORT_SPREAD",
                    "simbolo_a": sym_a,
                    "simbolo_b": sym_b,
                    "lato_a": "SELL",
                    "lato_b": "BUY",
                    "prezzo_limite_a": lim_a,
                    "prezzo_limite_b": lim_b,
                    "qty_a": valore_gamba / lim_a,
                    "qty_b": valore_gamba / lim_b,
                    "valore_usd": valore_gamba,
                    "z_ingresso": round(float(z), 2)
                })
                aggiungi_log(wallet, f"📌 ORDINE [{tipo}] {nome_coppia} (Z={z:.2f}, p={p_val:.3f})")
                nuovi_ordini += 1
            elif z < -SOGLIA_INGRESSO:
                lim_a = round(pa * (1 - RANGE_LIMITE), 5)
                lim_b = round(pb * (1 + RANGE_LIMITE), 5)
                wallet["ordini_pendenti"].append({
                    "mercato": tipo,
                    "coppia": nome_coppia,
                    "direzione": "LONG_SPREAD",
                    "simbolo_a": sym_a,
                    "simbolo_b": sym_b,
                    "lato_a": "BUY",
                    "lato_b": "SELL",
                    "prezzo_limite_a": lim_a,
                    "prezzo_limite_b": lim_b,
                    "qty_a": valore_gamba / lim_a,
                    "qty_b": valore_gamba / lim_b,
                    "valore_usd": valore_gamba,
                    "z_ingresso": round(float(z), 2)
                })
                aggiungi_log(wallet, f"📌 ORDINE [{tipo}] {nome_coppia} (Z={z:.2f}, p={p_val:.3f})")
                nuovi_ordini += 1
        except Exception:
            continue

    if nuovi_ordini == 0:
        aggiungi_log(wallet, f"Scansione 80 coppie (32 Crypto + 32 Forex + 16 Comm): {cointegrate_trovate} cointegrate, nessun Z > 1.75")

    salva_wallet(wallet)


if __name__ == "__main__":
    esegui_ciclo()
