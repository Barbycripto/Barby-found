import os
import json
import time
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


def risolvi_simbolo_kraken(simbolo, tickers):
    if simbolo in tickers:
        return simbolo
    alt_eur = simbolo.replace("/USDT", "/EUR")
    if alt_eur in tickers:
        return alt_eur
    alt_usd = simbolo.replace("/USDT", "/USD")
    if alt_usd in tickers:
        return alt_usd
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

    # 1. STRATEGIA CONTINUA BTC (+1.000 vendita e riacquisto immediato)
    simbolo_btc = "BTC/EUR" if "BTC/EUR" in tickers else risolvi_simbolo_kraken("BTC/USDT", tickers)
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
                        f"💰 VENDITA BTC @ {prezzo_btc_attuale:,.2f} -> +€{profitto_netto:,.2f} accantonati in Cassaforte Profitti"
                    )
                else:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + (ricavo_lordo - fee_uscita), 2)
                    aggiungi_log(wallet, f"🔄 Chiusura lotto BTC @ {prezzo_btc_attuale:,.2f}")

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
                f"🟢 ACQUISTO BTC ({simbolo_btc}) @ {prezzo_btc_attuale:,.2f} -> Target @ {target_btc:,.2f} (+1.000)"
            )

    # 2. SCANSIONE COPPIE (CUSTOM DA BACKTEST + STANDARD)
    coppie_da_analizzare = []
    chiavi_viste = set()

    for item in wallet.get("coppie_custom", []):
        sa = item.get("asset_a")
        sb = item.get("asset_b")
        soglia = float(item.get("soglia_z", 1.75))
        if sa and sb and (sa, sb) not in chiavi_viste:
            coppie_da_analizzare.append((sa, sb, soglia, True))
            chiavi_viste.add((sa, sb))

    for sa, sb in COPPIE_DEFAULT:
        if (sa, sb) not in chiavi_viste:
            coppie_da_analizzare.append((sa, sb, 1.75, False))
            chiavi_viste.add((sa, sb))

    cointegrate_trovate = 0

    for sa, sb, soglia_z, is_custom in coppie_da_analizzare:
        serie_a = get_serie_prezzi(sa, exchange, tickers)
        serie_b = get_serie_prezzi(sb, exchange, tickers)
        if serie_a is None or serie_b is None:
            continue

        n = min(len(serie_a), len(serie_b))
        if n < 45:
            continue
        serie_a = serie_a[-n:]
        serie_b = serie_b[-n:]

        try:
            _, p_val, _ = coint(serie_a, serie_b)
        except Exception:
            continue

        if p_val >= 0.05:
            continue

        cointegrate_trovate += 1
        win_rate, _ = calcola_win_rate_storico(serie_a, serie_b, soglia_z=soglia_z)
        if win_rate < 60.0 and not is_custom:
            continue

        ratio = serie_a / np.where(serie_b == 0, 1e-9, serie_b)
        media = np.mean(ratio[-30:])
        dev = np.std(ratio[-30:])
        if dev == 0:
            continue
        z_attuale = float((ratio[-1] - media) / dev)
        pair_label = f"{sa} / {sb}"

        pos_esistente = next((p for p in wallet["posizioni_aperte"] if p["coppia"] == pair_label), None)

        if pos_esistente:
            direzione = pos_esistente["direzione"]
            chiusura = (direzione == "LONG_SPREAD" and z_attuale >= -0.15) or (
                direzione == "SHORT_SPREAD" and z_attuale <= 0.15
            )
            if chiusura:
                alloc = float(pos_esistente["allocazione"])
                entry_ratio = float(pos_esistente["entry_ratio"])
                var_ratio = (ratio[-1] - entry_ratio) / entry_ratio
                if direzione == "SHORT_SPREAD":
                    var_ratio = -var_ratio
                pnl_lordo = alloc * var_ratio
                fee = alloc * fee_rate * 2
                pnl_netto = pnl_lordo - fee

                wallet["commissioni_totali"] = round(wallet["commissioni_totali"] + fee, 4)
                wallet["volume_totale"] = round(wallet["volume_totale"] + alloc, 2)

                if pnl_netto > 0:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + alloc, 2)
                    wallet["profit_vault"] = round(wallet["profit_vault"] + pnl_netto, 2)
                    aggiungi_log(
                        wallet,
                        f"🏦 CHIUSURA COPPIA {pair_label} -> +${pnl_netto:,.2f} accantonati in Cassaforte"
                    )
                else:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + alloc + pnl_netto, 2)
                    aggiungi_log(wallet, f"📉 CHIUSURA COPPIA {pair_label} -> ${pnl_netto:,.2f}")

                wallet["storico_chiuse"].insert(0, {
                    "data": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M"),
                    "asset": pair_label,
                    "ingresso": round(entry_ratio, 5),
                    "uscita": round(float(ratio[-1]), 5),
                    "pnl_netto": round(pnl_netto, 2),
                    "destinazione": "Cassaforte Profitti" if pnl_netto > 0 else "Capitale Operativo"
                })
                wallet["posizioni_aperte"] = [p for p in wallet["posizioni_aperte"] if p["coppia"] != pair_label]
        else:
            allocazione_pair = 500.0
            if abs(z_attuale) >= soglia_z and wallet["capitale_disponibile"] >= allocazione_pair and len(wallet["posizioni_aperte"]) < 8:
                direzione = "LONG_SPREAD" if z_attuale <= -soglia_z else "SHORT_SPREAD"
                wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] - allocazione_pair, 2)
                wallet["posizioni_aperte"].append({
                    "coppia": pair_label,
                    "direzione": direzione,
                    "z_ingresso": round(z_attuale, 2),
                    "entry_ratio": round(float(ratio[-1]), 6),
                    "p_value": round(float(p_val), 4),
                    "win_rate": win_rate,
                    "allocazione": allocazione_pair,
                    "aperto_il": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
                })
                aggiungi_log(
                    wallet,
                    f"🚀 APERTURA {direzione} su {pair_label} (Z={z_attuale:+.2f}, p={p_val:.4f}, WR={win_rate}%)"
                )

    # 3. REGISTRAZIONE EQUITY TOTALE
    valore_btc = sum(
        float(l["qty"]) * prezzo_btc_attuale for l in wallet["btc_lotti"]
    ) if prezzo_btc_attuale > 0 else sum(float(l["costo_usd"]) for l in wallet["btc_lotti"])
    valore_coppie = sum(float(p["allocazione"]) for p in wallet["posizioni_aperte"])
    equity_totale = round(wallet["capitale_disponibile"] + wallet["profit_vault"] + valore_btc + valore_coppie, 2)

    wallet["storico_equity"].append({
        "ts": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
        "equity": equity_totale
    })
    wallet["storico_equity"] = wallet["storico_equity"][-500:]

    aggiungi_log(
        wallet,
        f"Scan {len(coppie_da_analizzare)} coppie: {cointegrate_trovate} coint. | Lotti BTC: {len(wallet['btc_lotti'])}/3 | Cassaforte: ${wallet['profit_vault']:,.2f}"
    )
    salva_wallet(wallet)


if __name__ == "__main__":
    esegui_ciclo()
