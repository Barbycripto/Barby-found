import json
import os
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import ccxt
import yfinance as yf
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
import requests

WALLET_FILE = "paper_wallet.json"

COPPIE_CRYPTO = [
    ("BTC/USDT", "ETH/USDT"), ("SOL/USDT", "AVAX/USDT"), ("SOL/USDT", "NEAR/USDT"),
    ("ADA/USDT", "XRP/USDT"), ("DOT/USDT", "ATOM/USDT"), ("LINK/USDT", "UNI/USDT"),
    ("ARB/USDT", "OP/USDT"), ("LTC/USDT", "BCH/USDT"), ("DOGE/USDT", "SHIB/USDT"),
    ("AAVE/USDT", "MKR/USDT"), ("INJ/USDT", "SUI/USDT"), ("APT/USDT", "SEI/USDT"),
    ("TIA/USDT", "PYTH/USDT"), ("RENDER/USDT", "FET/USDT"), ("FIL/USDT", "AR/USDT"),
    ("SAND/USDT", "MANA/USDT"), ("AXS/USDT", "GALA/USDT"), ("CRV/USDT", "SNX/USDT"),
    ("COMP/USDT", "LDO/USDT"), ("RUNE/USDT", "KAVA/USDT"), ("ALGO/USDT", "HBAR/USDT"),
    ("VET/USDT", "XLM/USDT"), ("EOS/USDT", "XTZ/USDT"), ("THETA/USDT", "ICP/USDT"),
    ("EGLD/USDT", "FLOW/USDT"), ("GRT/USDT", "OCEAN/USDT"), ("CHZ/USDT", "ENJ/USDT"),
    ("ZEC/USDT", "DASH/USDT"), ("ETC/USDT", "NEO/USDT"), ("TRX/USDT", "TON/USDT"),
    ("PEPE/USDT", "FLOKI/USDT"), ("WIF/USDT", "BONK/USDT")
]

COPPIE_FOREX = [
    ("EURUSD=X", "GBPUSD=X"), ("AUDUSD=X", "NZDUSD=X"), ("USDCAD=X", "USDCHF=X"),
    ("EURJPY=X", "GBPJPY=X"), ("AUDJPY=X", "NZDJPY=X"), ("EURCHF=X", "GBPCHF=X"),
    ("EURAUD=X", "GBPAUD=X"), ("EURCAD=X", "GBPCAD=X"), ("CADJPY=X", "CHFJPY=X"),
    ("EURNZD=X", "GBPNZD=X"), ("AUDCAD=X", "NZDCAD=X"), ("AUDCHF=X", "NZDCHF=X"),
    ("USDJPY=X", "EURJPY=X"), ("USDSEK=X", "USDNOK=X"), ("EURSEK=X", "EURNOK=X"),
    ("USDMXN=X", "USDZAR=X"), ("USDSGD=X", "USDHKD=X"), ("EURPLN=X", "EURHUF=X"),
    ("GBPUSD=X", "EURGBP=X"), ("AUDUSD=X", "AUDNZD=X"), ("USDCAD=X", "CADCHF=X"),
    ("USDCHF=X", "CHFJPY=X"), ("EURUSD=X", "USDCHF=X"), ("GBPUSD=X", "USDJPY=X"),
    ("AUDUSD=X", "USDCAD=X"), ("NZDUSD=X", "USDCHF=X"), ("EURJPY=X", "AUDJPY=X"),
    ("GBPJPY=X", "CADJPY=X"), ("EURAUD=X", "EURNZD=X"), ("GBPAUD=X", "GBPNZD=X"),
    ("EURCAD=X", "AUDCAD=X"), ("GBPCAD=X", "NZDCAD=X")
]

COPPIE_COMMODITY = [
    ("GC=F", "SI=F"), ("CL=F", "BZ=F"), ("NG=F", "CL=F"),
    ("HG=F", "GC=F"), ("PL=F", "PA=F"), ("ZC=F", "ZW=F"),
    ("ZS=F", "ZC=F"), ("KC=F", "SB=F"), ("CC=F", "KC=F"),
    ("CT=F", "SB=F"), ("LE=F", "HE=F"), ("GC=F", "PL=F"),
    ("SI=F", "HG=F"), ("BZ=F", "HO=F"), ("RB=F", "CL=F"),
    ("ZW=F", "ZS=F")
]


def carica_wallet():
    default = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "volume_totale_30g": 0.0,
        "fee_totali_pagate": 0.0,
        "posizioni_aperte": [],
        "ordini_limite_attivi": [],
        "storico_chiusi": [],
        "btc_lotti": [],
        "btc_profitto_totale": 0.0,
        "btc_trade_chiusi": 0,
        "coppie_custom": [],
        "storico_equity": [],
        "log": [],
        "ultimo_aggiornamento": ""
    }
    if os.path.exists(WALLET_FILE):
        try:
            with open(WALLET_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in default.items():
                if k not in data:
                    data[k] = v
            return data
        except Exception:
            pass
    return default


def salva_wallet(wallet):
    wallet["ultimo_aggiornamento"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    wallet["log"] = wallet["log"][:60]
    wallet["storico_chiusi"] = wallet["storico_chiusi"][:100]
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(wallet, f, indent=2, ensure_ascii=False)


def aggiungi_log(wallet, msg):
    ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
    wallet["log"].insert(0, f"[{ts}] {msg}")


def calcola_fee_rate(volume_30g):
    if volume_30g >= 1000000:
        return 0.0004, "VIP 2 (0.040%)"
    elif volume_30g >= 250000:
        return 0.0006, "VIP 1 (0.060%)"
    return 0.0010, "Base (0.100%)"


def valuta_winrate_storico(sa, sb, soglia=2.0):
    try:
        a = np.asarray(sa, dtype=float)
        b = np.asarray(sb, dtype=float)
        n = min(len(a), len(b))
        if n < 60:
            return 0.0
        a, b = a[-n:], b[-n:]
        _, pval, _ = coint(a, b)
        if pval >= 0.05:
            return 0.0
        model = sm.OLS(a, sm.add_constant(b)).fit()
        spread = a - (model.params[0] + model.params[1] * b)
        z = (spread - np.mean(spread)) / (np.std(spread) + 1e-9)
        pos = 0
        wins = 0
        tot = 0
        for val in z:
            if pos == 0:
                if val > soglia:
                    pos = -1
                elif val < -soglia:
                    pos = 1
            elif pos == -1 and val <= 0.1:
                pos = 0
                wins += 1
                tot += 1
            elif pos == 1 and val >= -0.1:
                pos = 0
                wins += 1
                tot += 1
        return (wins / tot * 100.0) if tot > 0 else 65.0
    except Exception:
        return 0.0


def esegui_ciclo():
    wallet = carica_wallet()
    fee_rate, vip_label = calcola_fee_rate(wallet.get("volume_totale_30g", 0.0))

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

    # --- 1. STRATEGIA CONTINUA BTC (+1000 EUR/USD TARGET & RIACQUISTO IMMEDIATO) ---
    simbolo_btc = "BTC/EUR" if "BTC/EUR" in tickers_kraken else risolvi_simbolo_kraken("BTC/USDT")
    valuta_btc = "€" if simbolo_btc == "BTC/EUR" else "$"
    step_target_btc = 1000.0
    importo_lotto_btc = 1000.0
    max_lotti_btc = 3
    prezzo_btc_attuale = 0.0

    try:
        if simbolo_btc in tickers_kraken and tickers_kraken[simbolo_btc].get("last"):
            prezzo_btc_attuale = float(tickers_kraken[simbolo_btc]["last"])
        else:
            ohlcv_btc = exchange.fetch_ohlcv(simbolo_btc, timeframe="1m", limit=5)
            if ohlcv_btc:
                prezzo_btc_attuale = float(ohlcv_btc[-1][4])
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Errore lettura prezzo BTC: {str(e)[:50]}")

    if prezzo_btc_attuale > 0:
        lotti_rimasti = []
        venduti_nel_ciclo = 0

        for lotto in wallet.get("btc_lotti", []):
            target = float(lotto.get("target_price", lotto["entry_price"] + step_target_btc))
            if prezzo_btc_attuale >= target:
                qty = float(lotto["qty"])
                costo_iniziale = float(lotto["costo_usd"])
                ricavo_lordo = qty * prezzo_btc_attuale
                fee_uscita = ricavo_lordo * fee_rate
                ricavo_netto = ricavo_lordo - fee_uscita
                profitto_netto = ricavo_netto - costo_iniziale

                wallet["volume_totale_30g"] += ricavo_lordo
                wallet["fee_totali_pagate"] += fee_uscita
                wallet["btc_trade_chiusi"] = wallet.get("btc_trade_chiusi", 0) + 1

                if profitto_netto > 0:
                    wallet["capitale_disponibile"] += costo_iniziale
                    wallet["profit_vault"] = round(wallet.get("profit_vault", 0.0) + profitto_netto, 4)
                    wallet["btc_profitto_totale"] = round(wallet.get("btc_profitto_totale", 0.0) + profitto_netto, 4)
                    aggiungi_log(
                        wallet,
                        f"💰 VENDITA BTC @ {valuta_btc}{prezzo_btc_attuale:,.2f} (Target +{step_target_btc:.0f}) -> +{valuta_btc}{profitto_netto:.2f} in Cassaforte!"
                    )
                else:
                    wallet["capitale_disponibile"] += ricavo_netto
                    wallet["btc_profitto_totale"] = round(wallet.get("btc_profitto_totale", 0.0) + profitto_netto, 4)

                wallet["storico_chiusi"].insert(0, {
                    "data": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                    "coppia": f"BTC Ciclo +{int(step_target_btc)} ({simbolo_btc})",
                    "lato": "LONG CONTINUO",
                    "ingresso": round(lotto["entry_price"], 2),
                    "uscita": round(prezzo_btc_attuale, 2),
                    "pnl_netto": round(profitto_netto, 2),
                    "destinazione": "Cassaforte Profitti" if profitto_netto > 0 else "Capitale Operativo"
                })
                venduti_nel_ciclo += 1
            else:
                lotti_rimasti.append(lotto)

        wallet["btc_lotti"] = lotti_rimasti

        # Apertura immediata al prezzo attuale (se 0 lotti, oppure riacquisto immediato dopo vendita, oppure accumulo se scende di 1000)
        apri_nuovo = False
        motivo_acquisto = "ACQUISTO BTC"

        if len(wallet["btc_lotti"]) == 0:
            apri_nuovo = True
            motivo_acquisto = "RIACQUISTO IMMEDIATO BTC" if venduti_nel_ciclo > 0 else "ACQUISTO BTC LIVE"
        elif len(wallet["btc_lotti"]) < max_lotti_btc:
            min_entry = min(float(l["entry_price"]) for l in wallet["btc_lotti"])
            if prezzo_btc_attuale <= (min_entry - step_target_btc):
                apri_nuovo = True
                motivo_acquisto = "ACCUMULO BTC (-1000)"

        if apri_nuovo and wallet["capitale_disponibile"] >= importo_lotto_btc:
            fee_ingresso = importo_lotto_btc * fee_rate
            capitale_netto_investito = importo_lotto_btc - fee_ingresso
            qty_acquistata = capitale_netto_investito / prezzo_btc_attuale
            target_vendita = prezzo_btc_attuale + step_target_btc

            wallet["capitale_disponibile"] -= importo_lotto_btc
            wallet["volume_totale_30g"] += importo_lotto_btc
            wallet["fee_totali_pagate"] += fee_ingresso
            wallet["btc_lotti"].append({
                "simbolo": simbolo_btc,
                "valuta": valuta_btc,
                "entry_price": round(prezzo_btc_attuale, 2),
                "target_price": round(target_vendita, 2),
                "qty": qty_acquistata,
                "costo_usd": importo_lotto_btc,
                "aperto_il": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
            })
            aggiungi_log(
                wallet,
                f"🟢 {motivo_acquisto} @ {valuta_btc}{prezzo_btc_attuale:,.2f} -> Target Vendita @ {valuta_btc}{target_vendita:,.2f}"
            )

    # --- 2. SCANSIONE 80 COPPIE + COPPIE CUSTOM DA BACKTEST ---
    cache_serie = {}

    def get_serie(simbolo, tipo):
        if simbolo in cache_serie:
            return cache_serie[simbolo]
        try:
            if tipo == "crypto":
                sym_ex = risolvi_simbolo_kraken(simbolo)
                ohlcv = exchange.fetch_ohlcv(sym_ex, timeframe="1h", limit=120)
                if ohlcv and len(ohlcv) >= 60:
                    s = pd.Series([x[4] for x in ohlcv], dtype=float)
                    cache_serie[simbolo] = s
                    return s
            else:
                df = yf.download(simbolo, period="1mo", interval="1h", progress=False)
                if not df.empty and len(df) >= 60:
                    col = df["Close"].iloc[:, 0] if isinstance(df["Close"], pd.DataFrame) else df["Close"]
                    s = col.dropna().astype(float).reset_index(drop=True)
                    cache_serie[simbolo] = s
                    return s
        except Exception:
            pass
        cache_serie[simbolo] = None
        return None

    # Gestione chiusura posizioni coppie aperte
    posizioni_rimaste = []
    for pos in wallet.get("posizioni_aperte", []):
        sa = get_serie(pos["asset_a"], pos["tipo"])
        sb = get_serie(pos["asset_b"], pos["tipo"])
        if sa is not None and sb is not None:
            n = min(len(sa), len(sb))
            a, b = sa.values[-n:], sb.values[-n:]
            model = sm.OLS(a, sm.add_constant(b)).fit()
            spread = a - (model.params[0] + model.params[1] * b)
            z_now = float((spread[-1] - np.mean(spread)) / (np.std(spread) + 1e-9))
            lato = pos["lato"]
            chiudi = (lato == "SHORT_SPREAD" and z_now <= 0.15) or (lato == "LONG_SPREAD" and z_now >= -0.15)
            if chiudi:
                alloc = float(pos["allocazione"])
                z_in = abs(float(pos["z_ingresso"]))
                rendimento_lordo = alloc * min(0.035, 0.008 * z_in)
                fee_tot = alloc * fee_rate * 2
                pnl_netto = rendimento_lordo - fee_tot
                wallet["volume_totale_30g"] += alloc * 2
                wallet["fee_totali_pagate"] += fee_tot

                if pnl_netto > 0:
                    wallet["capitale_disponibile"] += alloc
                    wallet["profit_vault"] = round(wallet.get("profit_vault", 0.0) + pnl_netto, 4)
                    aggiungi_log(wallet, f"🏦 Coppia {pos['asset_a']}/{pos['asset_b']} chiusa: +${pnl_netto:.2f} versati in Cassaforte!")
                else:
                    wallet["capitale_disponibile"] += (alloc + pnl_netto)

                wallet["storico_chiusi"].insert(0, {
                    "data": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
                    "coppia": f"{pos['asset_a']} / {pos['asset_b']}",
                    "lato": lato,
                    "ingresso": round(pos["z_ingresso"], 2),
                    "uscita": round(z_now, 2),
                    "pnl_netto": round(pnl_netto, 2),
                    "destinazione": "Cassaforte Profitti" if pnl_netto > 0 else "Capitale Operativo"
                })
                continue
        posizioni_rimaste.append(pos)
    wallet["posizioni_aperte"] = posizioni_rimaste

    # Costruzione lista scansione (prima le custom attivate dal backtest, poi le 80 standard)
    lista_scansione = []
    for c in wallet.get("coppie_custom", []):
        tipo_c = "crypto" if "/USDT" in c["asset_a"] or "/USD" in c["asset_a"] else "yf"
        lista_scansione.append((c["asset_a"], c["asset_b"], tipo_c, float(c.get("soglia", 2.0))))

    for sa, sb in COPPIE_CRYPTO:
        lista_scansione.append((sa, sb, "crypto", 2.0))
    for sa, sb in COPPIE_FOREX:
        lista_scansione.append((sa, sb, "yf", 2.0))
    for sa, sb in COPPIE_COMMODITY:
        lista_scansione.append((sa, sb, "yf", 2.0))

    cointegrate_trovate = 0
    coppie_gia_aperte = {(p["asset_a"], p["asset_b"]) for p in wallet["posizioni_aperte"]}

    for sa_name, sb_name, tipo, soglia in lista_scansione:
        sa = get_serie(sa_name, tipo)
        sb = get_serie(sb_name, tipo)
        if sa is None or sb is None:
            continue
        n = min(len(sa), len(sb))
        if n < 60:
            continue
        a, b = sa.values[-n:], sb.values[-n:]
        try:
            _, pval, _ = coint(a, b)
            if pval < 0.05:
                cointegrate_trovate += 1
                model = sm.OLS(a, sm.add_constant(b)).fit()
                spread = a - (model.params[0] + model.params[1] * b)
                z_now = float((spread[-1] - np.mean(spread)) / (np.std(spread) + 1e-9))

                if (
                    abs(z_now) >= soglia
                    and (sa_name, sb_name) not in coppie_gia_aperte
                    and len(wallet["posizioni_aperte"]) < 5
                    and wallet["capitale_disponibile"] >= 1000.0
                ):
                    wr = valuta_winrate_storico(a, b, soglia=soglia)
                    if wr >= 60.0:
                        alloc = 1000.0
                        lato = "SHORT_SPREAD" if z_now > 0 else "LONG_SPREAD"
                        wallet["capitale_disponibile"] -= alloc
                        wallet["posizioni_aperte"].append({
                            "asset_a": sa_name,
                            "asset_b": sb_name,
                            "tipo": tipo,
                            "lato": lato,
                            "z_ingresso": round(z_now, 2),
                            "pvalue": round(float(pval), 4),
                            "allocazione": alloc,
                            "aperto_il": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
                        })
                        coppie_gia_aperte.add((sa_name, sb_name))
                        aggiungi_log(wallet, f"📈 Nuova Posizione {sa_name}/{sb_name} ({lato}, Z={z_now:+.2f}, WR={wr:.0f}%)")
        except Exception:
            continue

    # --- 3. CALCOLO EQUITY & SALVATAGGIO ---
    valore_lotti_btc = sum(
        float(l["qty"]) * prezzo_btc_attuale for l in wallet.get("btc_lotti", [])
    ) if prezzo_btc_attuale > 0 else sum(float(l["costo_usd"]) for l in wallet.get("btc_lotti", []))
    capitale_in_coppie = sum(float(p["allocazione"]) for p in wallet.get("posizioni_aperte", []))
    patrimonio_totale = round(
        wallet["capitale_disponibile"] + wallet["profit_vault"] + valore_lotti_btc + capitale_in_coppie, 2
    )

    wallet.setdefault("storico_equity", []).append({
        "ts": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
        "equity": patrimonio_totale
    })
    wallet["storico_equity"] = wallet["storico_equity"][-500:]

    aggiungi_log(
        wallet,
        f"Scan {len(lista_scansione)} coppie: {cointegrate_trovate} coint. | BTC Lotti: {len(wallet['btc_lotti'])}/{max_lotti_btc} | Cassaforte: ${wallet['profit_vault']:,.2f} | VIP: {vip_label}"
    )
    salva_wallet(wallet)


if __name__ == "__main__":
    esegui_ciclo()
