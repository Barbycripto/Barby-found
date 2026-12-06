import json
import os
from datetime import datetime, timezone
import ccxt
import numpy as np
import pandas as pd
import yfinance as yf
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"

COPPIE_CRYPTO = [
    ("BTC/USDT", "ETH/USDT"), ("BTC/USDT", "SOL/USDT"), ("BTC/USDT", "AVAX/USDT"), ("BTC/USDT", "ADA/USDT"),
    ("ETH/USDT", "SOL/USDT"), ("ETH/USDT", "AVAX/USDT"), ("ETH/USDT", "DOT/USDT"), ("ETH/USDT", "ADA/USDT"),
    ("SOL/USDT", "AVAX/USDT"), ("SOL/USDT", "NEAR/USDT"), ("SOL/USDT", "SUI/USDT"), ("SOL/USDT", "APT/USDT"),
    ("AVAX/USDT", "NEAR/USDT"), ("AVAX/USDT", "DOT/USDT"), ("ADA/USDT", "XRP/USDT"), ("XRP/USDT", "DOGE/USDT"),
    ("LINK/USDT", "DOT/USDT"), ("LINK/USDT", "UNI/USDT"), ("LINK/USDT", "AAVE/USDT"), ("UNI/USDT", "AAVE/USDT"),
    ("ARB/USDT", "OP/USDT"), ("ARB/USDT", "POL/USDT"), ("OP/USDT", "POL/USDT"), ("ARB/USDT", "ETH/USDT"),
    ("RENDER/USDT", "FET/USDT"), ("NEAR/USDT", "FET/USDT"), ("INJ/USDT", "SEI/USDT"), ("TIA/USDT", "SUI/USDT"),
    ("DOGE/USDT", "SHIB/USDT"), ("WIF/USDT", "BONK/USDT"), ("LTC/USDT", "BCH/USDT"), ("ATOM/USDT", "FIL/USDT"),
]

COPPIE_FOREX = [
    ("EURUSD=X", "GBPUSD=X"), ("AUDUSD=X", "NZDUSD=X"), ("EURUSD=X", "USDCHF=X"), ("USDJPY=X", "EURJPY=X"),
    ("GBPJPY=X", "EURJPY=X"), ("USDCAD=X", "AUDUSD=X"), ("EURGBP=X", "EURCHF=X"), ("AUDJPY=X", "NZDJPY=X"),
    ("CADJPY=X", "CHFJPY=X"), ("EURAUD=X", "GBPAUD=X"), ("EURNZD=X", "GBPNZD=X"), ("EURCAD=X", "GBPCAD=X"),
    ("AUDCAD=X", "NZDCAD=X"), ("AUDCHF=X", "NZDCHF=X"), ("GBPCHF=X", "USDCHF=X"), ("EURSEK=X", "EURNOK=X"),
    ("USDSEK=X", "USDNOK=X"), ("USDMXN=X", "USDCAD=X"), ("USDSGD=X", "EURUSD=X"), ("AUDUSD=X", "EURUSD=X"),
    ("NZDUSD=X", "GBPUSD=X"), ("USDJPY=X", "USDCHF=X"), ("EURJPY=X", "CHFJPY=X"), ("GBPJPY=X", "CADJPY=X"),
    ("EURAUD=X", "EURNZD=X"), ("GBPAUD=X", "GBPNZD=X"), ("EURCAD=X", "AUDCAD=X"), ("GBPCAD=X", "NZDCAD=X"),
    ("USDHKD=X", "USDSGD=X"), ("EURPLN=X", "EURHUF=X"), ("USDZAR=X", "USDMXN=X"), ("AUDNZD=X", "EURGBP=X"),
]

COPPIE_COMMODITIES = [
    ("GC=F", "SI=F"), ("GC=F", "PL=F"), ("SI=F", "PL=F"), ("PL=F", "PA=F"),
    ("GC=F", "HG=F"), ("SI=F", "HG=F"), ("CL=F", "BZ=F"), ("CL=F", "RB=F"),
    ("BZ=F", "NG=F"), ("CL=F", "NG=F"), ("ZW=F", "ZC=F"), ("ZC=F", "ZS=F"),
    ("ZW=F", "ZS=F"), ("KC=F", "SB=F"), ("KC=F", "CC=F"), ("CT=F", "SB=F"),
]

FINESTRA = 48
SOGLIA_USCITA = 0.20
STOP_LOSS_Z = 3.2
RANGE_LIMITE = 0.0015
ALLOCAZIONE_TRADE = 0.20
MAX_POSIZIONI = 3
VOLUME_MINIMO_CRYPTO = 10_000_000

BTC_LOTTO_USD = 500.0
BTC_TARGET_PCT = 0.0010
BTC_STEP_CALO_PCT = 0.0010
BTC_MAX_LOTTI = 8


def calcola_commissione_vip(volume_totale):
    if volume_totale >= 5_000_000:
        return 0.000025, "Istituzionale"
    elif volume_totale >= 1_000_000:
        return 0.00010, "VIP 3"
    elif volume_totale >= 250_000:
        return 0.00030, "VIP 2"
    elif volume_totale >= 50_000:
        return 0.00060, "VIP 1"
    return 0.00100, "Base"


def carica_wallet():
    default_wallet = {
        "capitale_iniziale": 10000.0,
        "liquidita": 10000.0,
        "volume_scambiato_usd": 0.0,
        "btc_scalp_completate": 0,
        "btc_scalp_pnl": 0.0,
        "btc_scalp_lotti": [],
        "ordini_pendenti": [],
        "posizioni_aperte": [],
        "storico_chiusi": [],
        "log": [],
        "ultimo_aggiornamento": "",
    }
    if os.path.exists(WALLET_FILE):
        with open(WALLET_FILE, "r") as f:
            data = json.load(f)
        for k, v in default_wallet.items():
            if k not in data:
                data[k] = v
        return data
    return default_wallet


def salva_wallet(wallet):
    wallet["ultimo_aggiornamento"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with open(WALLET_FILE, "w") as f:
        json.dump(wallet, f, indent=2)


def aggiungi_log(wallet, msg):
    ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
    wallet["log"].insert(0, f"[{ts}] {msg}")
    wallet["log"] = wallet["log"][:50]


def esegui_ciclo():
    wallet = carica_wallet()
    comm_attuale, livello_vip = calcola_commissione_vip(wallet["volume_scambiato_usd"])
    soglia_ingresso = 1.60 if livello_vip != "Base" else 1.80

    bybit = ccxt.bybit({"enableRateLimit": True})
    try:
        tickers_bybit = bybit.fetch_tickers()
    except Exception:
        tickers_bybit = {}

    # 1. MODULO SCALPER BTC (Obiettivo 1.000 operazioni a +0,10%)
    try:
        ohlcv_1m = bybit.fetch_ohlcv("BTC/USDT", timeframe="1m", limit=20)
        if ohlcv_1m:
            prezzo_btc_attuale = float(ohlcv_1m[-1][4])
            lotti_attivi = wallet["btc_scalp_lotti"]

            for candela in ohlcv_1m:
                high_1m = float(candela[2])
                low_1m = float(candela[3])
                nuovi_lotti = []
                for lotto in lotti_attivi:
                    if high_1m >= lotto["prezzo_vendita"]:
                        ricavo = lotto["qty_btc"] * lotto["prezzo_vendita"]
                        comm_v = ricavo * comm_attuale
                        pnl = ricavo - lotto["valore_usd"] - lotto["comm_acq"] - comm_v
                        wallet["liquidita"] += ricavo - comm_v
                        wallet["volume_scambiato_usd"] += ricavo
                        wallet["btc_scalp_completate"] += 1
                        wallet["btc_scalp_pnl"] += pnl
                    else:
                        nuovi_lotti.append(lotto)
                lotti_attivi = nuovi_lotti

                if len(lotti_attivi) < BTC_MAX_LOTTI and wallet["liquidita"] >= (BTC_LOTTO_USD * 1.02):
                    prezzo_rif = min([l["prezzo_acquisto"] for l in lotti_attivi]) if lotti_attivi else high_1m
                    soglia_acq = prezzo_rif * (1 - BTC_STEP_CALO_PCT) if lotti_attivi else high_1m
                    if low_1m <= soglia_acq:
                        p_acq = round(soglia_acq, 2)
                        comm_a = BTC_LOTTO_USD * comm_attuale
                        wallet["liquidita"] -= (BTC_LOTTO_USD + comm_a)
                        wallet["volume_scambiato_usd"] += BTC_LOTTO_USD
                        lotti_attivi.append({
                            "prezzo_acquisto": p_acq,
                            "prezzo_vendita": round(p_acq * (1 + BTC_TARGET_PCT), 2),
                            "qty_btc": round(BTC_LOTTO_USD / p_acq, 6),
                            "valore_usd": BTC_LOTTO_USD,
                            "comm_acq": round(comm_a, 4),
                        })

            wallet["btc_scalp_lotti"] = lotti_attivi
    except Exception as e:
        aggiungi_log(wallet, f"Nota Scalper BTC: {e}")

    # 2. SCANSIONE MULTI-MERCATO (80 COPPIE)
    cache_dati = {}

    def get_serie(simbolo, tipo):
        chiave = f"{tipo}:{simbolo}"
        if chiave in cache_dati:
            return cache_dati[chiave]
        try:
            if tipo == "CRYPTO":
                raw = bybit.fetch_ohlcv(simbolo, timeframe="15m", limit=FINESTRA + 15)
                df = pd.DataFrame(raw, columns=["ts", "o", "h", "l", "c", "v"])
            else:
                df_yf = yf.download(simbolo, period="5d", interval="15m", progress=False)
                if df_yf.empty:
                    return None
                if isinstance(df_yf.columns, pd.MultiIndex):
                    df_yf.columns = df_yf.columns.get_level_values(0)
                df = pd.DataFrame({
                    "h": df_yf["High"].values,
                    "l": df_yf["Low"].values,
                    "c": df_yf["Close"].values,
                }).dropna()
            if len(df) >= FINESTRA + 5:
                cache_dati[chiave] = df
                return df
        except Exception:
            return None
        return None

    tutte_coppie = (
        [(a, b, "CRYPTO") for a, b in COPPIE_CRYPTO]
        + [(a, b, "FOREX") for a, b in COPPIE_FOREX]
        + [(a, b, "COMMODITY") for a, b in COPPIE_COMMODITIES]
    )

    cointegrate = 0
    for sym_a, sym_b, mercato in tutte_coppie:
        if len(wallet["posizioni_aperte"]) >= MAX_POSIZIONI:
            break
        if mercato == "CRYPTO":
            if sym_a not in tickers_bybit or sym_b not in tickers_bybit:
                continue
            va = tickers_bybit[sym_a].get("quoteVolume") or 0
            vb = tickers_bybit[sym_b].get("quoteVolume") or 0
            if va < VOLUME_MINIMO_CRYPTO or vb < VOLUME_MINIMO_CRYPTO:
                continue

        dfa = get_serie(sym_a, mercato)
        dfb = get_serie(sym_b, mercato)
        if dfa is None or dfb is None:
            continue

        min_len = min(len(dfa), len(dfb))
        sa = dfa["c"].iloc[-min_len:].reset_index(drop=True)
        sb = dfb["c"].iloc[-min_len:].reset_index(drop=True)

        try:
            _, p_val, _ = coint(sa, sb)
            if p_val < 0.05:
                cointegrate += 1
        except Exception:
            continue

    comm_attuale, livello_vip = calcola_commissione_vip(wallet["volume_scambiato_usd"])
    aggiungi_log(
        wallet,
        f"BTC Ops: {wallet['btc_scalp_completate']}/1000 ({wallet['btc_scalp_pnl']:+.2f}$) | "
        f"80 Coppie: {cointegrate} coint. | {livello_vip} ({comm_attuale*100:.4f}%)"
    )
    salva_wallet(wallet)


if __name__ == "__main__":
    esegui_ciclo()
