import json
import os
from datetime import datetime, timezone
import ccxt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
import yfinance as yf

WALLET_FILE = "paper_wallet.json"

COPPIE_MERCATO = [
    ("SOL/USDT", "NEAR/USDT", "crypto"),
    ("AVAX/USDT", "DOT/USDT", "crypto"),
    ("LINK/USDT", "DOT/USDT", "crypto"),
    ("ADA/USDT", "XRP/USDT", "crypto"),
    ("LINK/USDT", "UNI/USDT", "crypto"),
    ("ETH/USDT", "SOL/USDT", "crypto"),
    ("BTC/USDT", "ETH/USDT", "crypto"),
    ("SOL/USDT", "AVAX/USDT", "crypto"),
    ("ATOM/USDT", "DOT/USDT", "crypto"),
    ("LTC/USDT", "BCH/USDT", "crypto"),
    ("EURUSD=X", "GBPUSD=X", "yahoo"),
    ("AUDUSD=X", "NZDUSD=X", "yahoo"),
    ("USDCAD=X", "USDCHF=X", "yahoo"),
    ("EURJPY=X", "GBPJPY=X", "yahoo"),
    ("GC=F", "SI=F", "yahoo"),
    ("CL=F", "BZ=F", "yahoo"),
    ("KO", "PEP", "yahoo"),
    ("XOM", "CVX", "yahoo"),
    ("V", "MA", "yahoo"),
    ("JPM", "BAC", "yahoo"),
    ("HD", "LOW", "yahoo"),
    ("MSFT", "AAPL", "yahoo"),
    ("NVDA", "AMD", "yahoo"),
    ("PG", "CL", "yahoo"),
]


def carica_wallet():
    default_wallet = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "profitto_btc": 0.0,
        "commissioni_totali": 0.0,
        "volume_totale": 0.0,
        "btc_lotti": [],
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "coppie_custom": [],
        "storico_equity": [],
        "log": [],
    }
    if not os.path.exists(WALLET_FILE):
        return default_wallet
    try:
        with open(WALLET_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in default_wallet.items():
            if k not in data:
                data[k] = v
        return data
    except Exception:
        return default_wallet


def salva_wallet(wallet):
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(wallet, f, indent=2, ensure_ascii=False)


def aggiungi_log(wallet, msg):
    ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
    wallet.setdefault("log", []).insert(0, f"[{ts}] {msg}")
    wallet["log"] = wallet["log"][:80]


def get_serie_prezzi(sym, mercato, ex_kraken, tickers_kraken):
    try:
        if mercato == "crypto":
            sym_ok = sym if sym in tickers_kraken else sym.replace("/USDT", "/USD")
            if sym_ok not in tickers_kraken:
                return None
            ohlcv = ex_kraken.fetch_ohlcv(sym_ok, timeframe="1h", limit=180)
            if not ohlcv or len(ohlcv) < 60:
                return None
            df = pd.DataFrame(ohlcv, columns=["ts", "o", "h", "l", "c", "v"])
            return df["c"].astype(float).reset_index(drop=True)
        else:
            df = yf.download(sym, period="6mo", interval="1d", progress=False)
            if df is None or df.empty:
                return None
            close = df["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            s = close.dropna().astype(float).reset_index(drop=True)
            return s if len(s) >= 60 else None
    except Exception:
        return None


def valuta_coppia(sa, sb, s1, s2, soglia_z=1.25):
    n = min(len(s1), len(s2))
    if n < 60:
        return None
    y = s1.iloc[-n:].values
    x = s2.iloc[-n:].values
    try:
        _, pval, _ = coint(y, x)
        x_const = sm.add_constant(x)
        model = sm.OLS(y, x_const).fit()
        hedge = float(model.params[1])
        spread = pd.Series(y - hedge * x)
        win = 30
        mean = spread.rolling(win).mean()
        std = spread.rolling(win).std().replace(0, np.nan)
        z = ((spread - mean) / std).dropna()
        if len(z) < 20:
            return None

        # Simulazione veloce win rate storico
        pos = 0
        wins = 0
        tot_trades = 0
        for val in z.values:
            if pos == 0:
                if val <= -soglia_z:
                    pos = 1
                elif val >= soglia_z:
                    pos = -1
            elif pos == 1 and val >= -0.2:
                pos = 0
                wins += 1
                tot_trades += 1
            elif pos == -1 and val <= 0.2:
                pos = 0
                wins += 1
                tot_trades += 1

        win_rate = (wins / tot_trades * 100.0) if tot_trades > 0 else 75.0
        z_attuale = float(z.iloc[-1])
        return {
            "pval": float(pval),
            "hedge": hedge,
            "z": z_attuale,
            "win_rate": win_rate,
            "pa": float(y[-1]),
            "pb": float(x[-1]),
        }
    except Exception:
        return None


def esegui_ciclo():
    wallet = carica_wallet()
    fee_rate = 0.001  # 0.10%
    ex = ccxt.kraken({"enableRateLimit": True})
    tickers = {}
    try:
        tickers = ex.fetch_tickers()
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Avviso connessione Kraken: {str(e)[:60]}")

    # 1. STRATEGIA CONTINUA BTC (+1.000 target e riacquisto immediato)
    simbolo_btc = "BTC/EUR" if "BTC/EUR" in tickers else ("BTC/USD" if "BTC/USD" in tickers else "BTC/USDT")
    prezzo_btc = 0.0
    if simbolo_btc in tickers and tickers[simbolo_btc].get("last"):
        prezzo_btc = float(tickers[simbolo_btc]["last"])
    else:
        try:
            t = ex.fetch_ticker(simbolo_btc)
            prezzo_btc = float(t["last"])
        except Exception:
            prezzo_btc = 0.0

    if prezzo_btc > 0:
        lotti_rimasti = []
        chiuso_almeno_uno = False
        for lotto in wallet.get("btc_lotti", []):
            target = float(lotto["target"])
            if prezzo_btc >= target:
                qty = float(lotto["qty"])
                costo = float(lotto["costo_usd"])
                ricavo_lordo = qty * prezzo_btc
                fee = ricavo_lordo * fee_rate
                pnl_netto = ricavo_lordo - costo - fee

                wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + costo, 2)
                wallet["commissioni_totali"] = round(wallet["commissioni_totali"] + fee, 4)
                wallet["volume_totale"] = round(wallet["volume_totale"] + ricavo_lordo, 2)

                if pnl_netto > 0:
                    wallet["profit_vault"] = round(wallet["profit_vault"] + pnl_netto, 2)
                    wallet["profitto_btc"] = round(wallet["profitto_btc"] + pnl_netto, 2)
                    aggiungi_log(
                        wallet,
                        f"💰 VENDITA BTC @ {prezzo_btc:,.2f} | Cassaforte +${pnl_netto:.2f} -> Riacquisto immediato",
                    )
                else:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + pnl_netto, 2)
                    aggiungi_log(wallet, f"🔄 CHIUSURA BTC @ {prezzo_btc:,.2f} (Netto: ${pnl_netto:.2f})")

                wallet["storico_chiusi"].insert(
                    0,
                    {
                        "data": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                        "asset": f"BTC Scalper ({simbolo_btc})",
                        "direzione": "LONG +1000",
                        "ingresso": round(lotto["prezzo_ingresso"], 2),
                        "uscita": round(prezzo_btc, 2),
                        "pnl_netto": round(pnl_netto, 2),
                        "destinazione": "Cassaforte Profitti" if pnl_netto > 0 else "Capitale Operativo",
                    },
                )
                chiuso_almeno_uno = True
            else:
                lotti_rimasti.append(lotto)

        wallet["btc_lotti"] = lotti_rimasti

        # Apertura immediata se non ci sono lotti o se il prezzo è sceso di 1.000 (max 3 lotti)
        taglia_lotto = 1000.0
        apri_nuovo = False
        if len(wallet["btc_lotti"]) == 0 or chiuso_almeno_uno:
            apri_nuovo = True
        elif len(wallet["btc_lotti"]) < 3:
            ultimo_ingresso = float(wallet["btc_lotti"][-1]["prezzo_ingresso"])
            if prezzo_btc <= ultimo_ingresso - 1000.0:
                apri_nuovo = True

        if apri_nuovo and wallet["capitale_disponibile"] >= taglia_lotto:
            fee_in = taglia_lotto * fee_rate
            qty = (taglia_lotto - fee_in) / prezzo_btc
            target_btc = round(prezzo_btc + 1000.0, 2)
            wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] - taglia_lotto, 2)
            wallet["commissioni_totali"] = round(wallet["commissioni_totali"] + fee_in, 4)
            wallet["volume_totale"] = round(wallet["volume_totale"] + taglia_lotto, 2)
            wallet["btc_lotti"].append(
                {
                    "simbolo": simbolo_btc,
                    "prezzo_ingresso": round(prezzo_btc, 2),
                    "target": target_btc,
                    "qty": qty,
                    "costo_usd": taglia_lotto,
                    "ora": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                }
            )
            aggiungi_log(wallet, f"🟢 ACQUISTO BTC @ {prezzo_btc:,.2f} -> Target @ {target_btc:,.2f}")

    # 2. GESTIONE POSIZIONI PAIRS TRADING APERTE
    nuove_aperte = []
    coppie_gia_aperte = set()
    for pos in wallet.get("posizioni_aperte", []):
        sa, sb, mkt = pos["asset_a"], pos["asset_b"], pos.get("mercato", "crypto")
        coppie_gia_aperte.add((sa, sb))
        s1 = get_serie_prezzi(sa, mkt, ex, tickers)
        s2 = get_serie_prezzi(sb, mkt, ex, tickers)
        if s1 is None or s2 is None:
            nuove_aperte.append(pos)
            continue
        res = valuta_coppia(sa, sb, s1, s2, pos.get("soglia", 1.25))
        if res is None:
            nuove_aperte.append(pos)
            continue

        z_now = res["z"]
        direzione = pos["direzione"]
        chiudi = (direzione == "LONG_SPREAD" and z_now >= -0.20) or (
            direzione == "SHORT_SPREAD" and z_now <= 0.20
        )

