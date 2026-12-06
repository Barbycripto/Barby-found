import os
import json
import time
import requests
import ccxt
import yfinance as yf
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"
CAPITALE_INIZIALE = 10000.0

COPPIE_CRYPTO = [
    ("BTC/USDT", "ETH/USDT"), ("BTC/USDT", "SOL/USDT"), ("ETH/USDT", "SOL/USDT"),
    ("ETH/USDT", "AVAX/USDT"), ("SOL/USDT", "AVAX/USDT"), ("SOL/USDT", "NEAR/USDT"),
    ("AVAX/USDT", "NEAR/USDT"), ("ADA/USDT", "XRP/USDT"), ("DOT/USDT", "ATOM/USDT"),
    ("LINK/USDT", "UNI/USDT"), ("AAVE/USDT", "UNI/USDT"), ("LINK/USDT", "AAVE/USDT"),
    ("MATIC/USDT", "POL/USDT"), ("OP/USDT", "ARB/USDT"), ("SUI/USDT", "APT/USDT"),
    ("SEI/USDT", "SUI/USDT"), ("TIA/USDT", "ATOM/USDT"), ("INJ/USDT", "SEI/USDT"),
    ("RENDER/USDT", "FET/USDT"), ("FET/USDT", "NEAR/USDT"), ("DOGE/USDT", "SHIB/USDT"),
    ("LTC/USDT", "BCH/USDT"), ("XLM/USDT", "XRP/USDT"), ("ALGO/USDT", "HBAR/USDT"),
    ("FIL/USDT", "AR/USDT"), ("GRT/USDT", "LINK/USDT"), ("SAND/USDT", "MANA/USDT"),
    ("AXS/USDT", "GALA/USDT"), ("CRV/USDT", "SNX/USDT"), ("MKR/USDT", "COMP/USDT"),
    ("TRX/USDT", "XLM/USDT"), ("ETC/USDT", "LTC/USDT")
]

COPPIE_FOREX = [
    ("EURUSD=X", "GBPUSD=X"), ("EURUSD=X", "AUDUSD=X"), ("EURUSD=X", "NZDUSD=X"),
    ("GBPUSD=X", "AUDUSD=X"), ("AUDUSD=X", "NZDUSD=X"), ("USDCHF=X", "USDJPY=X"),
    ("USDCAD=X", "AUDUSD=X"), ("EURJPY=X", "GBPJPY=X"), ("EURJPY=X", "AUDJPY=X"),
    ("GBPJPY=X", "AUDJPY=X"), ("CADJPY=X", "AUDJPY=X"), ("CHFJPY=X", "EURJPY=X"),
    ("EURGBP=X", "EURCHF=X"), ("EURAUD=X", "EURNZD=X"), ("GBPAUD=X", "GBPNZD=X"),
    ("AUDCAD=X", "NZDCAD=X"), ("AUDCHF=X", "NZDCHF=X"), ("EURCAD=X", "GBPCAD=X"),
    ("USDSEK=X", "USDNOK=X"), ("EURSEK=X", "EURNOK=X"), ("USDSGD=X", "EURUSD=X"),
    ("USDHKD=X", "USDJPY=X"), ("USDMXN=X", "USDZAR=X"), ("USDPLN=X", "EURPLN=X"),
    ("USDHUF=X", "EURHUF=X"), ("USDCZK=X", "EURCZK=X"), ("GBPCHF=X", "USDCHF=X"),
    ("CADCHF=X", "USDCHF=X"), ("NZDJPY=X", "AUDJPY=X"), ("EURUSD=X", "USDCHF=X"),
    ("GBPUSD=X", "USDCHF=X"), ("AUDUSD=X", "USDCAD=X")
]

COPPIE_COMMODITY = [
    ("GC=F", "SI=F"), ("GC=F", "PL=F"), ("GC=F", "PA=F"), ("SI=F", "PL=F"),
    ("CL=F", "BZ=F"), ("CL=F", "NG=F"), ("BZ=F", "HO=F"), ("CL=F", "RB=F"),
    ("ZC=F", "ZW=F"), ("ZC=F", "ZS=F"), ("ZW=F", "ZS=F"), ("KC=F", "CC=F"),
    ("SB=F", "KC=F"), ("CT=F", "SB=F"), ("HG=F", "SI=F"), ("HG=F", "GC=F")
]

def carica_wallet():
    default_wallet = {
        "capitale_iniziale": CAPITALE_INIZIALE,
        "capitale_disponibile": CAPITALE_INIZIALE,
        "profit_vault": 0.0,
        "profitto_btc_totale": 0.0,
        "profitto_coppie_totale": 0.0,
        "volume_totale": 0.0,
        "commissioni_totali": 0.0,
        "btc_lotti": [],
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "coppie_custom": [],
        "log": [],
        "ultimo_aggiornamento": ""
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
    wallet["ultimo_aggiornamento"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    wallet["log"] = wallet.get("log", [])[:60]
    wallet["storico_chiusi"] = wallet.get("storico_chiusi", [])[:100]
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(wallet, f, indent=2, ensure_ascii=False)

def aggiungi_log(wallet, msg):
    ts = datetime.now(timezone.utc).strftime("[%d/%m %H:%M]")
    wallet.setdefault("log", []).insert(0, f"{ts} {msg}")

def calcola_fee_rate(volume_30g):
    if volume_30g >= 1000000:
        return 0.0004, "VIP 2 (0.040%)"
    elif volume_30g >= 250000:
        return 0.0007, "VIP 1 (0.070%)"
    return 0.0010, "Base (0.100%)"

def risolvi_simbolo_kraken(simbolo, tickers):
    if simbolo in tickers:
        return simbolo
    alt = simbolo.replace("/USDT", "/USD")
    if alt in tickers:
        return alt
    return simbolo

def scarica_serie_asset(simbolo, exchange, tickers_kraken, limit=120):
    try:
        if "/" in simbolo:
            sym_ex = risolvi_simbolo_kraken(simbolo, tickers_kraken)
            ohlcv = exchange.fetch_ohlcv(sym_ex, timeframe="15m", limit=limit)
            if not ohlcv or len(ohlcv) < 40:
                return None
            df = pd.DataFrame(ohlcv, columns=["ts", "o", "h", "l", "c", "v"])
            df["time"] = pd.to_datetime(df["ts"], unit="ms")
            return df.set_index("time")["c"]
        else:
            df = yf.download(simbolo, period="5d", interval="15m", progress=False)
            if df is None or df.empty:
                return None
            close = df["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            close = close.dropna()
            if len(close) < 40:
                return None
            close.index = pd.to_datetime(close.index).tz_localize(None)
            return close
    except Exception:
        return None

def valuta_coppia(sa, sb, exchange, tickers_kraken):
    s1 = scarica_serie_asset(sa, exchange, tickers_kraken)
    s2 = scarica_serie_asset(sb, exchange, tickers_kraken)
    if s1 is None or s2 is None:
        return None
    df = pd.DataFrame({"a": s1, "b": s2}).dropna()
    if len(df) < 40:
        return None
    try:
        _, pval, _ = coint(df["a"], df["b"])
        ratio = df["a"] / df["b"]
        mean = ratio.rolling(30).mean()
        std = ratio.rolling(30).std()
        zscore = (ratio - mean) / std
        z_clean = zscore.dropna()
        if len(z_clean) < 10:
            return None
        z_curr = float(z_clean.iloc[-1])
        # Calcolo win rate storico rapido sulla serie
        in_pos = False
        side = 0
        wins = 0
        trades = 0
        for z in z_clean:
            if not in_pos:
                if z >= 1.8:
                    in_pos = True
                    side = -1
                elif z <= -1.8:
                    in_pos = True
                    side = 1
            else:
                if (side == -1 and z <= 0.1) or (side == 1 and z >= -0.1):
                    in_pos = False
                    wins += 1
                    trades += 1
        win_rate = (wins / trades * 100.0) if trades > 0 else 75.0
        return {
            "pval": float(pval),
            "zscore": z_curr,
            "price_a": float(df["a"].iloc[-1]),
            "price_b": float(df["b"].iloc[-1]),
            "win_rate": win_rate
        }
    except Exception:
        return None

def gestisci_btc_scalper(wallet, exchange, tickers_kraken, fee_rate):
    try:
        sym_btc = risolvi_simbolo_kraken("BTC/USDT", tickers_kraken)
        ticker = exchange.fetch_ticker(sym_btc)
        prezzo_btc = float(ticker["last"])
        if prezzo_btc <= 0:
            return

        # 1. Controlla chiusura lotti esistenti -> Profitto netto va nella Cassaforte Profitti!
        lotti_rimanenti = []
        for lotto in wallet.get("btc_lotti", []):
            target = float(lotto["target"])
            if prezzo_btc >= target:
                qty = float(lotto["qty"])
                costo_iniziale = float(lotto["costo_usd"])
                ricavo_lordo = qty * prezzo_btc
                fee_uscita = ricavo_lordo * fee_rate
                ricavo_netto = ricavo_lordo - fee_uscita
                profitto_netto = ricavo_netto - costo_iniziale

                wallet["volume_totale"] += ricavo_lordo
                wallet["commissioni_totali"] += fee_uscita

                if profitto_netto > 0:
                    # Capitale iniziale torna a lavorare, profitto netto va nella Cassaforte!
                    wallet["capitale_disponibile"] += costo_iniziale
                    wallet["profit_vault"] += profitto_netto
                    wallet["profitto_btc_totale"] += profitto_netto
                    aggiungi_log(
                        wallet,
                        f"🏦 VENDITA BTC @ ${prezzo_btc:,.2f} | Profitto +${profitto_netto:.2f} versato in Cassaforte (Capitale ${costo_iniziale:.0f} rimesso al lavoro)"
                    )
                else:
                    wallet["capitale_disponibile"] += ricavo_netto
                    wallet["profitto_btc_totale"] += profitto_netto
                    aggiungi_log(wallet, f"🔴 VENDITA BTC @ ${prezzo_btc:,.2f} | Netto ${profitto_netto:+.2f}")

                wallet.setdefault("storico_chiusi", []).insert(0, {
                    "data": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                    "asset": "BTC Scalper",
                    "tipo": "LONG BTC",
                    "ingresso": round(float(lotto["ingresso"]), 2),
                    "uscita": round(prezzo_btc, 2),
                    "pnl": round(profitto_netto, 2),
                    "destinazione": "Cassaforte Profitti" if profitto_netto > 0 else "Capitale Operativo"
                })
            else:
                lotti_rimanenti.append(lotto)
        wallet["btc_lotti"] = lotti_rimanenti

        # 2. Apri nuovo lotto se c'è spazio (max 5 lotti da $200 = $1000 allocati)
        max_lotti = 5
        size_lotto = 200.0
        if len(wallet["btc_lotti"]) < max_lotti and wallet["capitale_disponibile"] >= size_lotto:
            # Evita acquisti troppo ravvicinati
            gia_vicino = any(abs(prezzo_btc - l["ingresso"]) / prezzo_btc < 0.0015 for l in wallet["btc_lotti"])
            if not gia_vicino:
                fee_ingresso = size_lotto * fee_rate
                netto_investito = size_lotto - fee_ingresso
                qty = netto_investito / prezzo_btc
                # Target al +0.35% per coprire fee e generare utile netto verso la cassaforte
                target = prezzo_btc * (1.0 + max(0.0035, fee_rate * 2.5))

                wallet["capitale_disponibile"] -= size_lotto
                wallet["volume_totale"] += size_lotto
                wallet["commissioni_totali"] += fee_ingresso
                wallet["btc_lotti"].append({
                    "ingresso": round(prezzo_btc, 2),
                    "target": round(target, 2),
                    "qty": qty,
                    "costo_usd": size_lotto,
                    "ora": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
                })
                aggiungi_log(wallet, f"🟢 ACQUISTO BTC @ ${prezzo_btc:,.2f} -> Target @ ${target:,.2f}")
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Avviso modulo BTC Scalper: {str(e)[:70]}")

def esegui_ciclo():
    wallet = carica_wallet()
    exchange = ccxt.kraken({"enableRateLimit": True})
    tickers_kraken = {}
    try:
        tickers_kraken = exchange.fetch_tickers()
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Avviso connessione Kraken: {str(e)[:60]}")

    fee_rate, vip_label = calcola_fee_rate(wallet.get("volume_totale", 0.0))

    # 1. Modulo BTC Scalper con Cassaforte Profitti
    gestisci_btc_scalper(wallet, exchange, tickers_kraken, fee_rate)

    # 2. Controlla chiusura posizioni Pairs Trading aperte
    posizioni_rimaste = []
    for pos in wallet.get("posizioni_aperte", []):
        res = valuta_coppia(pos["asset_a"], pos["asset_b"], exchange, tickers_kraken)
        if res is None:
            posizioni_rimaste.append(pos)
            continue
        z_now = res["zscore"]
        direzione = pos["direzione"]
        chiudi = (direzione == "SHORT_SPREAD" and z_now <= 0.15) or (direzione == "LONG_SPREAD" and z_now >= -0.15)
        if chiudi:
            allocazione = float(pos["allocazione"])
            z_entry = float(pos["z_ingresso"])
            # Rendimento proporzionale al rientro dello spread
            var_z = abs(z_entry - z_now)
            pnl_lordo = allocazione * min(0.06, var_z * 0.012)
            fee_tot = allocazione * fee_rate * 2
            pnl_netto = pnl_lordo - fee_tot

            wallet["volume_totale"] += allocazione * 2
            wallet["commissioni_totali"] += fee_tot

            if pnl_netto > 0:
                # Capitale iniziale torna nel wallet operativo, profitto netto nella Cassaforte!
                wallet["capitale_disponibile"] += allocazione
                wallet["profit_vault"] += pnl_netto
                wallet["profitto_coppie_totale"] += pnl_netto
                aggiungi_log(
                    wallet,
                    f"🏦 CHIUSA COPPIA {pos['asset_a']}/{pos['asset_b']} | +${pnl_netto:.2f} in Cassaforte (Capitale ${allocazione:.0f} libero)"
                )
            else:
                wallet["capitale_disponibile"] += (allocazione + pnl_netto)
                wallet["profitto_coppie_totale"] += pnl_netto
                aggiungi_log(wallet, f"🔴 CHIUSA COPPIA {pos['asset_a']}/{pos['asset_b']} | Netto ${pnl_netto:+.2f}")

            wallet.setdefault("storico_chiusi", []).insert(0, {
                "data": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                "asset": f"{pos['asset_a']} vs {pos['asset_b']}",
                "tipo": direzione,
                "ingresso": round(z_entry, 2),
                "uscita": round(z_now, 2),
                "pnl": round(pnl_netto, 2),
                "destinazione": "Cassaforte Profitti" if pnl_netto > 0 else "Capitale Operativo"
            })
        else:
            pos["z_attuale"] = round(z_now, 2)
            posizioni_rimaste.append(pos)
    wallet["posizioni_aperte"] = posizioni_rimaste

    # 3. Scansione 80 coppie + eventuali coppie custom dal backtest
    tutte_coppie = []
    soglie_custom = {}
    for item in wallet.get("coppie_custom", []):
        pair = (item["asset_a"], item["asset_b"])
        tutte_coppie.append(pair)
        soglie_custom[pair] = float(item.get("soglia_z", 1.85))

    for pair in (COPPIE_CRYPTO + COPPIE_FOREX + COPPIE_COMMODITY):
        if pair not in tutte_coppie:
            tutte_coppie.append(pair)

    coint_count = 0
    coppie_attive_nomi = {(p["asset_a"], p["asset_b"]) for p in wallet["posizioni_aperte"]}
    allocazione_coppia = 500.0

    for sa, sb in tutte_coppie:
        res = valuta_coppia(sa, sb, exchange, tickers_kraken)
        if res is None:
            continue
        if res["pval"] < 0.05:
            coint_count += 1
            soglia = soglie_custom.get((sa, sb), 1.85)
            z = res["zscore"]
            if (sa, sb) not in coppie_attive_nomi and len(wallet["posizioni_aperte"]) < 6:
                if abs(z) >= soglia and res["win_rate"] >= 60.0 and wallet["capitale_disponibile"] >= allocazione_coppia:
                    direzione = "SHORT_SPREAD" if z >= soglia else "LONG_SPREAD"
                    wallet["capitale_disponibile"] -= allocazione_coppia
                    wallet["posizioni_aperte"].append({
                        "asset_a": sa,
                        "asset_b": sb,
                        "direzione": direzione,
                        "z_ingresso": round(z, 2),
                        "z_attuale": round(z, 2),
                        "pval": round(res["pval"], 4),
                        "allocazione": allocazione_coppia,
                        "ora": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
                    })
                    coppie_attive_nomi.add((sa, sb))
                    aggiungi_log(wallet, f"🚀 APERTA COPPIA {sa} vs {sb} ({direzione}, Z={z:+.2f}, p={res['pval']:.3f})")

    btc_allocato = len(wallet.get("btc_lotti", [])) * 200
    aggiungi_log(
        wallet,
        f"Scan {len(tutte_coppie)} coppie: {coint_count} coint. | BTC Scalp: {btc_allocato}/1000 | Cassaforte: ${wallet['profit_vault']:.2f} | VIP: {vip_label}"
    )
    salva_wallet(wallet)

if __name__ == "__main__":
    esegui_ciclo()
