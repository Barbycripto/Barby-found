import os
import json
import time
import base64
import requests
import ccxt
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"

COPPIE_CRYPTO = [
    ("BTC/USDT", "ETH/USDT"), ("SOL/USDT", "AVAX/USDT"), ("SOL/USDT", "NEAR/USDT"),
    ("ADA/USDT", "DOT/USDT"), ("LINK/USDT", "UNI/USDT"), ("ATOM/USDT", "DOT/USDT"),
    ("APT/USDT", "SUI/USDT"), ("ARB/USDT", "OP/USDT"), ("AAVE/USDT", "MKR/USDT"),
    ("DOGE/USDT", "SHIB/USDT"), ("XRP/USDT", "XLM/USDT"), ("LTC/USDT", "BCH/USDT"),
    ("FIL/USDT", "AR/USDT"), ("RENDER/USDT", "FET/USDT"), ("INJ/USDT", "SEI/USDT"),
    ("TIA/USDT", "DYM/USDT"), ("ALGO/USDT", "HBAR/USDT"), ("VET/USDT", "IOTA/USDT"),
    ("SAND/USDT", "MANA/USDT"), ("AXS/USDT", "GALA/USDT"), ("CRV/USDT", "SNX/USDT"),
    ("COMP/USDT", "LDO/USDT"), ("GRT/USDT", "OCEAN/USDT"), ("IMX/USDT", "MATIC/USDT"),
    ("ETC/USDT", "ZEC/USDT"), ("XTZ/USDT", "EOS/USDT"), ("RUNE/USDT", "KAVA/USDT"),
    ("EGLD/USDT", "FLOW/USDT"), ("MINA/USDT", "ROSE/USDT"), ("CHZ/USDT", "ENJ/USDT"),
    ("1INCH/USDT", "SUSHI/USDT"), ("BAT/USDT", "ZRX/USDT")
]

COPPIE_FOREX = [
    ("EURUSD=X", "GBPUSD=X"), ("AUDUSD=X", "NZDUSD=X"), ("USDCHF=X", "USDJPY=X"),
    ("EURJPY=X", "GBPJPY=X"), ("USDCAD=X", "AUDCAD=X"), ("EURGBP=X", "EURCHF=X"),
    ("AUDJPY=X", "NZDJPY=X"), ("CADJPY=X", "CHFJPY=X"), ("EURAUD=X", "EURNZD=X"),
    ("GBPAUD=X", "GBPNZD=X"), ("AUDCHF=X", "NZDCHF=X"), ("CADCHF=X", "USDCHF=X"),
    ("EURCAD=X", "GBPCAD=X"), ("USDSGD=X", "USDHKD=X"), ("USDNOK=X", "USDSEK=X"),
    ("EURNOK=X", "EURSEK=X"), ("USDMXN=X", "USDZAR=X"), ("EURPLN=X", "EURHUF=X"),
    ("AUDNZD=X", "GBPCAD=X"), ("USDTRY=X", "EURTRY=X"), ("GBPCHF=X", "EURCHF=X"),
    ("NZDCAD=X", "AUDCAD=X"), ("SGDJPY=X", "HKDJPY=X"), ("NOKJPY=X", "SEKJPY=X"),
    ("EURUSD=X", "AUDUSD=X"), ("GBPUSD=X", "NZDUSD=X"), ("USDJPY=X", "CADJPY=X"),
    ("EURJPY=X", "AUDJPY=X"), ("GBPJPY=X", "NZDJPY=X"), ("USDCAD=X", "USDNOK=X"),
    ("EURUSD=X", "USDCHF=X"), ("GBPUSD=X", "USDCHF=X")
]

COPPIE_COMM = [
    ("GC=F", "SI=F"), ("CL=F", "BZ=F"), ("HG=F", "PL=F"), ("PA=F", "PL=F"),
    ("ZC=F", "ZW=F"), ("ZS=F", "ZM=F"), ("ZL=F", "ZS=F"), ("KC=F", "SB=F"),
    ("CC=F", "KC=F"), ("CT=F", "SB=F"), ("NG=F", "HO=F"), ("RB=F", "CL=F"),
    ("GC=F", "PA=F"), ("SI=F", "HG=F"), ("LE=F", "HE=F"), ("ZO=F", "ZC=F")
]

def carica_wallet():
    default_wallet = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "btc_lotti": [],
        "btc_profitto_totale": 0.0,
        "volume_totale": 0.0,
        "commissioni_totali": 0.0,
        "coppie_custom": [],
        "log": [],
        "ultimo_alert_calcio": ""
    }
    if os.path.exists(WALLET_FILE):
        try:
            with open(WALLET_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                for k, v in default_wallet.items():
                    if k not in data:
                        data[k] = v
                return data
        except Exception:
            pass
    return default_wallet

def salva_wallet(wallet):
    wallet["log"] = wallet["log"][:60]
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(wallet, f, indent=2, ensure_ascii=False)

def aggiungi_log(wallet, msg):
    ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
    wallet["log"].insert(0, f"[{ts}] {msg}")

def calcola_fee_rate(volume):
    if volume >= 1000000:
        return 0.0004, "VIP 3 (0.040%)"
    elif volume >= 250000:
        return 0.0006, "VIP 2 (0.060%)"
    elif volume >= 50000:
        return 0.0008, "VIP 1 (0.080%)"
    return 0.0010, "Base (0.100%)"

def valuta_win_rate_storico(sa, sb, soglia=1.75):
    try:
        spread = (sa - sa.mean()) / (sa.std() + 1e-9) - (sb - sb.mean()) / (sb.std() + 1e-9)
        z = (spread - spread.mean()) / (spread.std() + 1e-9)
        in_pos = 0
        wins = 0
        trades = 0
        for val in z:
            if in_pos == 0:
                if val > soglia:
                    in_pos = -1
                elif val < -soglia:
                    in_pos = 1
            elif (in_pos == -1 and val <= 0.15) or (in_pos == 1 and val >= -0.15):
                trades += 1
                wins += 1
                in_pos = 0
            elif (in_pos == -1 and val > soglia * 2.0) or (in_pos == 1 and val < -soglia * 2.0):
                trades += 1
                in_pos = 0
        if trades == 0:
            return 100.0
        return (wins / trades) * 100.0
    except Exception:
        return 0.0

def esegui_ciclo():
    wallet = carica_wallet()
    fee_rate, vip_label = calcola_fee_rate(wallet.get("volume_totale", 0.0))

    exchange = ccxt.kraken({"enableRateLimit": True})
    tickers_kraken = {}
    try:
        tickers_kraken = exchange.fetch_tickers()
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Avviso connessione Exchange: {str(e)[:60]}")

    def risolvi_simbolo_kraken(simbolo):
        if simbolo in tickers_kraken:
            return simbolo
        alt = simbolo.replace("/USDT", "/USD")
        if alt in tickers_kraken:
            return alt
        return simbolo

    # 1. Modulo BTC Scalper
    try:
        simbolo_btc = risolvi_simbolo_kraken("BTC/USDT")
        ohlcv_btc = exchange.fetch_ohlcv(simbolo_btc, timeframe="1m", limit=15)
        if ohlcv_btc and len(ohlcv_btc) >= 5:
            prezzo_btc = float(ohlcv_btc[-1][4])
            nuovi_lotti = []
            for lotto in wallet["btc_lotti"]:
                if prezzo_btc >= lotto["target"]:
                    ricavo = lotto["qty"] * prezzo_btc
                    fee_out = ricavo * fee_rate
                    profitto = ricavo - lotto["costo_usd"] - fee_out
                    wallet["capitale_disponibile"] += (ricavo - fee_out)
                    wallet["btc_profitto_totale"] += profitto
                    wallet["volume_totale"] += ricavo
                    wallet["commissioni_totali"] += fee_out
                    aggiungi_log(wallet, f"💰 VENDITA BTC @ ${prezzo_btc:,.2f} | Profitto: ${profitto:+.2f}")
                else:
                    nuovi_lotti.append(lotto)
            wallet["btc_lotti"] = nuovi_lotti

            if len(wallet["btc_lotti"]) < 5 and wallet["capitale_disponibile"] >= 200:
                costo_lotto = 200.0
                fee_in = costo_lotto * fee_rate
                qty = (costo_lotto - fee_in) / prezzo_btc
                target_price = prezzo_btc * 1.0010
                wallet["capitale_disponibile"] -= costo_lotto
                wallet["volume_totale"] += costo_lotto
                wallet["commissioni_totali"] += fee_in
                wallet["btc_lotti"].append({
                    "entry": prezzo_btc,
                    "target": target_price,
                    "qty": qty,
                    "costo_usd": costo_lotto,
                    "ts": datetime.now(timezone.utc).isoformat()
                })
                aggiungi_log(wallet, f"🟢 ACQUISTO BTC @ ${prezzo_btc:,.2f} -> Target @ ${target_price:,.2f}")
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Errore modulo BTC Scalper: {str(e)[:60]}")

    # 2. Scansione Coppie (80 standard + Custom attivate automaticamente)
    tutte_coppie = []
    for c in wallet.get("coppie_custom", []):
        tutte_coppie.append((c["asset_a"], c["asset_b"], c.get("soglia_z", 1.75), True))
    for a, b in (COPPIE_CRYPTO + COPPIE_FOREX + COPPIE_COMM):
        tutte_coppie.append((a, b, 1.75, False))

    cache_serie = {}
    def get_serie(sym):
        if sym in cache_serie:
            return cache_serie[sym]
        try:
            if "/" in sym:
                sym_ex = risolvi_simbolo_kraken(sym)
                ohlcv = exchange.fetch_ohlcv(sym_ex, timeframe="15m", limit=80)
                s = pd.Series([x[4] for x in ohlcv], dtype=float)
            else:
                df = yf.download(sym, period="5d", interval="15m", progress=False)
                if df.empty:
                    return None
                s = df["Close"].squeeze().dropna().astype(float).tail(80)
            if len(s) >= 40:
                cache_serie[sym] = s.reset_index(drop=True)
                return cache_serie[sym]
        except Exception:
            pass
        return None

    coint_count = 0
    for sym_a, sym_b, soglia_z, is_custom in tutte_coppie:
        sa = get_serie(sym_a)
        sb = get_serie(sym_b)
        if sa is None or sb is None:
            continue
        min_len = min(len(sa), len(sb))
        sa, sb = sa.tail(min_len).reset_index(drop=True), sb.tail(min_len).reset_index(drop=True)
        try:
            _, pval, _ = coint(sa, sb)
            if pval < 0.05:
                coint_count += 1
                win_rate = valuta_win_rate_storico(sa, sb, soglia_z)
                spread = (sa - sa.mean()) / (sa.std() + 1e-9) - (sb - sb.mean()) / (sb.std() + 1e-9)
                z_live = float((spread.iloc[-1] - spread.mean()) / (spread.std() + 1e-9))

                gia_aperta = any(p["pair"] == f"{sym_a} vs {sym_b}" for p in wallet["posizioni_aperte"])
                if not gia_aperta and abs(z_live) >= soglia_z and win_rate >= 60.0 and len(wallet["posizioni_aperte"]) < 6 and wallet["capitale_disponibile"] >= 500:
                    alloc = 500.0
                    fee_in = alloc * fee_rate
                    wallet["capitale_disponibile"] -= alloc
                    wallet["volume_totale"] += alloc
                    wallet["commissioni_totali"] += fee_in
                    direzione = "SHORT A / LONG B" if z_live > 0 else "LONG A / SHORT B"
                    wallet["posizioni_aperte"].append({
                        "pair": f"{sym_a} vs {sym_b}",
                        "direzione": direzione,
                        "z_entry": round(z_live, 2),
                        "pval": round(float(pval), 4),
                        "win_rate": round(win_rate, 1),
                        "allocazione": alloc,
                        "ts": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
                    })
                    tag = " [AUTO-CUSTOM]" if is_custom else ""
                    aggiungi_log(wallet, f"🚀 APERTURA COPPIA{tag}: {sym_a} vs {sym_b} | Z={z_live:+.2f} | p={pval:.3f} | WR={win_rate:.0f}%")
                elif gia_aperta and abs(z_live) <= 0.25:
                    nuove_pos = []
                    for pos in wallet["posizioni_aperte"]:
                        if pos["pair"] == f"{sym_a} vs {sym_b}":
                            pnl = pos["allocazione"] * 0.015
                            fee_out = (pos["allocazione"] + pnl) * fee_rate
                            netto = pnl - fee_out
                            wallet["capitale_disponibile"] += (pos["allocazione"] + netto)
                            wallet["volume_totale"] += pos["allocazione"]
                            wallet["commissioni_totali"] += fee_out
                            wallet["storico_chiusi"].insert(0, {
                                "pair": pos["pair"],
                                "direzione": pos["direzione"],
                                "pnl": round(netto, 2),
                                "ts": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
                            })
                            aggiungi_log(wallet, f"✅ CHIUSURA COPPIA: {pos['pair']} | PnL: ${netto:+.2f}")
                        else:
                            nuove_pos.append(pos)
                    wallet["posizioni_aperte"] = nuove_pos
        except Exception:
            continue

    btc_usato = sum(l["costo_usd"] for l in wallet["btc_lotti"])
    aggiungi_log(wallet, f"Scan {len(tutte_coppie)} coppie: {coint_count} coint. | BTC Scalp: {int(btc_usato)}/1000 | VIP: {vip_label}")
    salva_wallet(wallet)

if __name__ == "__main__":
    esegui_ciclo()
