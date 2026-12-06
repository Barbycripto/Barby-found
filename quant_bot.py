import os
import json
import ccxt
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timezone
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"

COPPIE_DEFAULT = [
    ("SOL/USDT", "NEAR/USDT"), ("AVAX/USDT", "DOT/USDT"), ("LINK/USDT", "DOT/USDT"),
    ("ADA/USDT", "XRP/USDT"), ("LINK/USDT", "UNI/USDT"), ("ETH/USDT", "SOL/USDT"),
    ("BTC/USDT", "ETH/USDT"), ("SOL/USDT", "AVAX/USDT"), ("ATOM/USDT", "DOT/USDT"),
    ("ALGO/USDT", "XLM/USDT"), ("FIL/USDT", "ICP/USDT"), ("AAVE/USDT", "UNI/USDT"),
    ("EURUSD=X", "GBPUSD=X"), ("AUDUSD=X", "NZDUSD=X"), ("USDCHF=X", "EURCHF=X"),
    ("GC=F", "SI=F"), ("CL=F", "BZ=F"), ("KO", "PEP"), ("V", "MA"), ("XOM", "CVX")
]


def carica_wallet():
    default_data = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "btc_profitto_totale": 0.0,
        "commissioni_totali": 0.0,
        "volume_totale": 0.0,
        "btc_lotti": [],
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiuse": [],
        "coppie_custom": [],
        "storico_equity": [],
        "log": []
    }
    if not os.path.exists(WALLET_FILE):
        return default_data
    try:
        with open(WALLET_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Migrazione eventuale vecchia chiave storico_chiusi -> storico_chiuse
        if "storico_chiusi" in data and "storico_chiuse" not in data:
            data["storico_chiuse"] = data.pop("storico_chiusi")
        for k, v in default_data.items():
            if k not in data:
                data[k] = v
        return data
    except Exception:
        return default_data


def salva_wallet(wallet):
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(wallet, f, indent=2, ensure_ascii=False)


def aggiungi_log(wallet, msg):
    ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
    riga = f"[{ts}] {msg}"
    wallet["log"].insert(0, riga)
    wallet["log"] = wallet["log"][:120]


def normalizza_simbolo_da_backtest(simbolo):
    """Converte ticker Yahoo crypto (es. SOL-USD) in formato Kraken (SOL/USDT)."""
    if not simbolo:
        return simbolo
    s = simbolo.strip().upper()
    if s.endswith("-USD"):
        base = s.replace("-USD", "")
        return f"{base}/USDT"
    return simbolo


def risolvi_simbolo_kraken(simbolo, tickers):
    if simbolo in tickers:
        return simbolo
    alt_usd = simbolo.replace("/USDT", "/USD")
    if alt_usd in tickers:
        return alt_usd
    alt_eur = simbolo.replace("/USDT", "/EUR")
    if alt_eur in tickers:
        return alt_eur
    return simbolo


def get_serie_prezzi(simbolo, exchange, tickers, limit=120):
    try:
        if "/" in simbolo:
            sym = risolvi_simbolo_kraken(simbolo, tickers)
            ohlcv = exchange.fetch_ohlcv(sym, timeframe="15m", limit=limit)
            if not ohlcv or len(ohlcv) < 40:
                return None
            df = pd.DataFrame(ohlcv, columns=["ts", "o", "h", "l", "c", "v"])
            return df["c"].astype(float).values
        else:
            df = yf.download(simbolo, period="60d", interval="1h", progress=False)
            if df is None or len(df) < 40:
                return None
            close = df["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            return close.dropna().astype(float).values[-limit:]
    except Exception:
        return None


def calcola_win_rate_storico(sa, sb, soglia_z=1.75, finestra=30):
    n = min(len(sa), len(sb))
    if n < finestra + 15:
        return 0.0, 0
    sa = sa[-n:]
    sb = sb[-n:]
    ratio = sa / np.where(sb == 0, 1e-9, sb)
    s = pd.Series(ratio)
    mean = s.rolling(finestra).mean()
    std = s.rolling(finestra).std().replace(0, np.nan)
    z = ((s - mean) / std).dropna().values

    posizione = 0
    entry_z = 0.0
    vinte = 0
    totali = 0
    for val in z:
        if posizione == 0:
            if val <= -soglia_z:
                posizione = 1
                entry_z = val
            elif val >= soglia_z:
                posizione = -1
                entry_z = val
        elif posizione == 1 and val >= -0.15:
            totali += 1
            if val > entry_z:
                vinte += 1
            posizione = 0
        elif posizione == -1 and val <= 0.15:
            totali += 1
            if val < entry_z:
                vinte += 1
            posizione = 0

    if totali == 0:
        return 65.0, 0
    return round((vinte / totali) * 100, 1), totali


def esegui_ciclo():
    wallet = carica_wallet()
    exchange = ccxt.kraken({"enableRateLimit": True})
    tickers = {}
    try:
        tickers = exchange.fetch_tickers()
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Avviso connessione Kraken: {str(e)[:60]}")

    fee_rate = 0.0010  # 0.100%

    # 1. STRATEGIA CONTINUA BTC (+$1.000 vendita e riacquisto immediato)
    simbolo_btc = risolvi_simbolo_kraken("BTC/USDT", tickers)
    prezzo_btc_attuale = 0.0
    try:
        if simbolo_btc in tickers and tickers[simbolo_btc].get("last"):
            prezzo_btc_attuale = float(tickers[simbolo_btc]["last"])
        else:
            t_btc = exchange.fetch_ticker(simbolo_btc)
            prezzo_btc_attuale = float(t_btc["last"])
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Lettura BTC ({simbolo_btc}) non riuscita: {str(e)[:50]}")

    if prezzo_btc_attuale > 0:
        lotti_rimasti = []
        venduto_almeno_uno = False
        for lotto in wallet["btc_lotti"]:
            target = float(lotto["target"])
            if prezzo_btc_attuale >= target:
                qty = float(lotto["qty"])
                costo_iniziale = float(lotto["costo_usd"])
                ricavo_lordo = qty * prezzo_btc_attuale
                fee_uscita = ricavo_lordo * fee_rate
                profitto_netto = ricavo_lordo - costo_iniziale - fee_uscita

                wallet["commissioni_totali"] = round(wallet["commissioni_totali"] + fee_uscita, 4)
                wallet["volume_totale"] = round(wallet["volume_totale"] + ricavo_lordo, 2)

                if profitto_netto > 0:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + costo_iniziale, 2)
                    wallet["profit_vault"] = round(wallet["profit_vault"] + profitto_netto, 2)
                    wallet["btc_profitto_totale"] = round(wallet["btc_profitto_totale"] + profitto_netto, 2)
                    aggiungi_log(
                        wallet,
                        f"💰 VENDITA BTC @ ${prezzo_btc_attuale:,.2f} -> +${profitto_netto:,.2f} accantonati in Cassaforte Profitti"
                    )
                else:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + (ricavo_lordo - fee_uscita), 2)
                    aggiungi_log(wallet, f"🔄 Chiusura lotto BTC @ ${prezzo_btc_attuale:,.2f}")

                wallet["storico_chiuse"].insert(0, {
                    "data": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M"),
                    "asset": f"BTC Continua ({simbolo_btc})",
                    "ingresso": round(float(lotto["ingresso"]), 2),
                    "uscita": round(prezzo_btc_attuale, 2),
                    "pnl_netto": round(profitto_netto, 2),
                    "destinazione": "Cassaforte Profitti" if profitto_netto > 0 else "Capitale Operativo"
                })
                wallet["storico_chiuse"] = wallet["storico_chiuse"][:100]
                venduto_almeno_uno = True
            else:
                lotti_rimasti.append(lotto)

        wallet["btc_lotti"] = lotti_rimasti

        taglia_lotto = 1000.0
        max_lotti = 3
        apri_nuovo_btc = False

        if len(wallet["btc_lotti"]) == 0 or venduto_almeno_uno:
            apri_nuovo_btc = True
        elif len(wallet["btc_lotti"]) < max_lotti:
            ultimo_ingresso = float(wallet["btc_lotti"][-1]["ingresso"])
            if prezzo_btc_attuale <= ultimo_ingresso - 1000.0:
                apri_nuovo_btc = True

        if apri_nuovo_btc and wallet["capitale_disponibile"] >= taglia_lotto:
            fee_ingresso = taglia_lotto * fee_rate
            importo_netto = taglia_lotto - fee_ingresso
            qty_btc = importo_netto / prezzo_btc_attuale
            target_btc = prezzo_btc_attuale + 1000.0

            wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] - taglia_lotto, 2)
            wallet["commissioni_totali"] = round(wallet["commissioni_totali"] + fee_ingresso, 4)
            wallet["volume_totale"] = round(wallet["volume_totale"] + taglia_lotto, 2)

            wallet["btc_lotti"].append({
                "simbolo": simbolo_btc,
                "ingresso": round(prezzo_btc_attuale, 2),
                "target": round(target_btc, 2),
                "qty": round(qty_btc, 8),
                "costo_usd": taglia_lotto,
                "aperto_il": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
            })
            aggiungi_log(
                wallet,
                f"🟢 ACQUISTO BTC ({simbolo_btc}) @ ${prezzo_btc_attuale:,.2f} -> Target @ ${target_btc:,.2f} (+$1.000)"
            )

    # 2. SCANSIONE COPPIE (CUSTOM DA BACKTEST + STANDARD)
    coppie_da_analizzare = []
    chiavi_viste = set()

    for item in wallet.get("coppie_custom", []):
        raw_a = item.get("sym_a") or item.get("asset_a")
        raw_b = item.get("sym_b") or item.get("asset_b")
        sa = normalizza_simbolo_da_backtest(raw_a)
        sb = normalizza_simbolo_da_backtest(raw_b)
        soglia = float(item.get("soglia_z", 1.75))
        if sa and sb and (sa, sb) not in chiavi_viste:
            coppie_da_analizzare.append((sa, sb, soglia, True))
            chiavi_viste.add((sa, sb))

    for sa, sb in COPPIE_DEFAULT:
        if (sa, sb) not in chiavi_viste:
