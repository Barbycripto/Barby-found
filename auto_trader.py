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
    ("UNI/USDT", "AAVE/USDT", "crypto"),
    ("FIL/USDT", "ICP/USDT", "crypto"),
    ("DOGE/USDT", "XRP/USDT", "crypto"),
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
    now_iso = datetime.now(timezone.utc).isoformat()
    default_wallet = {
        "data_avvio": now_iso,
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
    wallet["log"] = wallet["log"][:100]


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


def valuta_coppia(sa, sb, s1, s2, soglia_z=1.15):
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
        win = 25
        mean = spread.rolling(win).mean()
        std = spread.rolling(win).std().replace(0, np.nan)
        z = ((spread - mean) / std).dropna()
        if len(z) < 20:
            return None

        pos = 0
        wins = 0
        tot_trades = 0
        for val in z.values:
            if pos == 0:
                if val <= -soglia_z:
                    pos = 1
                elif val >= soglia_z:
                    pos = -1
            elif pos == 1 and val >= -0.15:
                pos = 0
                wins += 1
                tot_trades += 1
            elif pos == -1 and val <= 0.15:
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
    fee_rate = 0.0008
    ex = ccxt.kraken({"enableRateLimit": True})
    tickers = {}
    try:
        tickers = ex.fetch_tickers()
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Avviso connessione Kraken: {str(e)[:60]}")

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
                        f"💰 SELL BTC @ {prezzo_btc:,.2f} | Cassaforte +${pnl_netto:.2f} -> Riacquisto immediato",
                    )
                else:
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + pnl_netto, 2)
                    aggiungi_log(wallet, f"🔄 SELL BTC @ {prezzo_btc:,.2f} (Netto: ${pnl_netto:.2f})")

                wallet["storico_chiusi"].insert(
                    0,
                    {
                        "data": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                        "asset": f"BTC Scalper ({simbolo_btc})",
                        "direzione": "BUY -> SELL",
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

        taglia_lotto = 1000.0
        apri_nuovo = False
        if len(wallet["btc_lotti"]) == 0 or chiuso_almeno_uno:
            apri_nuovo = True
        elif len(wallet["btc_lotti"]) < 5:
            ultimo_ingresso = float(wallet["btc_lotti"][-1]["prezzo_ingresso"])
            step_discesa = min(800.0, prezzo_btc * 0.008)
            if prezzo_btc <= ultimo_ingresso - step_discesa:
                apri_nuovo = True

        if apri_nuovo and wallet["capitale_disponibile"] >= taglia_lotto:
            fee_in = taglia_lotto * fee_rate
            qty = (taglia_lotto - fee_in) / prezzo_btc
            incremento = min(1000.0, round(prezzo_btc * 0.009, 2))
            target_btc = round(prezzo_btc + incremento, 2)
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
            aggiungi_log(wallet, f"🟢 BUY BTC @ {prezzo_btc:,.2f} -> Target SELL @ {target_btc:,.2f}")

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
        res = valuta_coppia(sa, sb, s1, s2, pos.get("soglia", 1.15))
        if res is None:
            nuove_aperte.append(pos)
            continue

        z_now = res["z"]
        direzione = pos["direzione"]
        take_profit = (direzione == "LONG_SPREAD" and z_now >= -0.15) or (
            direzione == "SHORT_SPREAD" and z_now <= 0.15
        )
        stop_loss = abs(z_now) >= 3.20

        if take_profit or stop_loss:
            alloc = float(pos["allocazione"])
            z_in = abs(float(pos["z_ingresso"]))
            if take_profit:
                var_z = max(z_in - abs(z_now), 0.25)
                pnl_lordo = alloc * 0.018 * var_z
            else:
                pnl_lordo = -alloc * 0.015
            fee = alloc * fee_rate
            pnl_netto = pnl_lordo - fee

            wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + alloc, 2)
            wallet["commissioni_totali"] = round(wallet["commissioni_totali"] + fee, 4)
            wallet["volume_totale"] = round(wallet["volume_totale"] + alloc, 2)

            if pnl_netto > 0:
                wallet["profit_vault"] = round(wallet["profit_vault"] + pnl_netto, 2)
                aggiungi_log(wallet, f"🏦 SELL COPPIA {sa}/{sb} | Cassaforte +${pnl_netto:.2f}")
            else:
                wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] + pnl_netto, 2)
                aggiungi_log(wallet, f"🛡️ STOP COPPIA {sa}/{sb} | Netto ${pnl_netto:.2f}")

            wallet["storico_chiusi"].insert(
                0,
                {
                    "data": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                    "asset": f"{sa} vs {sb}",
                    "direzione": direzione,
                    "ingresso": round(pos["z_ingresso"], 2),
                    "uscita": round(z_now, 2),
                    "pnl_netto": round(pnl_netto, 2),
                    "destinazione": "Cassaforte Profitti" if pnl_netto > 0 else "Capitale Operativo",
                },
            )
        else:
            pos["z_attuale"] = round(z_now, 2)
            nuove_aperte.append(pos)

    wallet["posizioni_aperte"] = nuove_aperte

    lista_scan = []
    for c in wallet.get("coppie_custom", []):
        lista_scan.append((c["asset_a"], c["asset_b"], c.get("mercato", "yahoo"), float(c.get("soglia", 1.15)), True))
    for sa, sb, mkt in COPPIE_MERCATO:
        lista_scan.append((sa, sb, mkt, 1.15, False))

    coint_count = 0
    for sa, sb, mkt, soglia, is_custom in lista_scan:
        if len(wallet["posizioni_aperte"]) >= 8:
            break
        if (sa, sb) in coppie_gia_aperte:
            continue

        s1 = get_serie_prezzi(sa, mkt, ex, tickers)
        s2 = get_serie_prezzi(sb, mkt, ex, tickers)
        if s1 is None or s2 is None:
            continue

        res = valuta_coppia(sa, sb, s1, s2, soglia)
        if res is None:
            continue

        if res["pval"] < 0.08 or is_custom:
            coint_count += 1
            if abs(res["z"]) >= soglia and res["win_rate"] >= 55.0:
                alloc = 1000.0
                if wallet["capitale_disponibile"] >= alloc:
                    direzione = "LONG_SPREAD" if res["z"] < 0 else "SHORT_SPREAD"
                    fee_in = alloc * fee_rate
                    wallet["capitale_disponibile"] = round(wallet["capitale_disponibile"] - alloc, 2)
                    wallet["commissioni_totali"] = round(wallet["commissioni_totali"] + fee_in, 4)
                    wallet["volume_totale"] = round(wallet["volume_totale"] + alloc, 2)
                    wallet["posizioni_aperte"].append(
                        {
                            "asset_a": sa,
                            "asset_b": sb,
                            "mercato": mkt,
                            "direzione": direzione,
                            "z_ingresso": round(res["z"], 2),
                            "z_attuale": round(res["z"], 2),
                            "soglia": soglia,
                            "pval": round(res["pval"], 4),
                            "allocazione": alloc,
                            "ora": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                        }
                    )
                    coppie_gia_aperte.add((sa, sb))
                    aggiungi_log(
                        wallet,
                        f"📈 BUY COPPIA {sa}/{sb} ({direzione}) | Z={res['z']:+.2f} | p={res['pval']:.3f}",
                    )

    val_btc = sum(l.get("qty", 0) * prezzo_btc for l in wallet.get("btc_lotti", [])) if prezzo_btc > 0 else sum(
        l.get("costo_usd", 0) for l in wallet.get("btc_lotti", [])
    )
    val_coppie = sum(p.get("allocazione", 0) for p in wallet.get("posizioni_aperte", []))
    equity_tot = round(wallet["capitale_disponibile"] + wallet["profit_vault"] + val_btc + val_coppie, 2)
    wallet.setdefault("storico_equity", []).append(
        {"ts": datetime.now(timezone.utc).strftime("%d/%m %H:%M"), "equity": equity_tot}
    )
    wallet["storico_equity"] = wallet["storico_equity"][-500:]
    wallet["storico_chiusi"] = wallet["storico_chiusi"][:100]

    aggiungi_log(
        wallet,
        f"Ciclo Buy/Sell: {coint_count} coppie valide | Aperte: {len(wallet['posizioni_aperte'])} | Cassaforte: ${wallet['profit_vault']:.2f}",
    )
    salva_wallet(wallet)


if __name__ == "__main__":
    esegui_ciclo()
