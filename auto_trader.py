import json
import os
from datetime import datetime, timezone
import ccxt
import yfinance as yf
import pandas as pd
import numpy as np
import requests
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"

COPPIE_CRYPTO = [
    ("BTC/USDT", "ETH/USDT"), ("BTC/USDT", "SOL/USDT"), ("BTC/USDT", "AVAX/USDT"), ("BTC/USDT", "LINK/USDT"),
    ("ETH/USDT", "SOL/USDT"), ("ETH/USDT", "AVAX/USDT"), ("ETH/USDT", "LINK/USDT"), ("ETH/USDT", "UNI/USDT"),
    ("SOL/USDT", "AVAX/USDT"), ("SOL/USDT", "NEAR/USDT"), ("SOL/USDT", "SUI/USDT"), ("SOL/USDT", "APT/USDT"),
    ("AVAX/USDT", "DOT/USDT"), ("AVAX/USDT", "ATOM/USDT"), ("AVAX/USDT", "NEAR/USDT"), ("AVAX/USDT", "FTM/USDT"),
    ("LINK/USDT", "UNI/USDT"), ("LINK/USDT", "AAVE/USDT"), ("LINK/USDT", "MKR/USDT"), ("LINK/USDT", "GRT/USDT"),
    ("ARB/USDT", "OP/USDT"), ("ARB/USDT", "MATIC/USDT"), ("OP/USDT", "IMX/USDT"), ("ADA/USDT", "XRP/USDT"),
    ("RENDER/USDT", "FET/USDT"), ("INJ/USDT", "TIA/USDT"), ("SEI/USDT", "SUI/USDT"), ("DOGE/USDT", "SHIB/USDT"),
    ("TRX/USDT", "XLM/USDT"), ("LTC/USDT", "BCH/USDT"), ("ETC/USDT", "FIL/USDT"), ("ALGO/USDT", "HBAR/USDT")
]

COPPIE_FOREX = [
    ("EURUSD=X", "GBPUSD=X"), ("EURUSD=X", "AUDUSD=X"), ("EURUSD=X", "NZDUSD=X"), ("EURUSD=X", "CHF=X"),
    ("GBPUSD=X", "AUDUSD=X"), ("GBPUSD=X", "NZDUSD=X"), ("GBPUSD=X", "EURGBP=X"), ("GBPUSD=X", "USDJPY=X"),
    ("AUDUSD=X", "NZDUSD=X"), ("AUDUSD=X", "USDCAD=X"), ("AUDUSD=X", "AUDJPY=X"), ("AUDUSD=X", "EURAUD=X"),
    ("USDCAD=X", "USDCHF=X"), ("USDCAD=X", "USDJPY=X"), ("USDCAD=X", "NZDUSD=X"), ("USDCAD=X", "EURCAD=X"),
    ("EURJPY=X", "GBPJPY=X"), ("EURJPY=X", "AUDJPY=X"), ("EURJPY=X", "CADJPY=X"), ("EURJPY=X", "CHFJPY=X"),
    ("EURCHF=X", "USDCHF=X"), ("EURCHF=X", "GBPCHF=X"), ("EURCHF=X", "AUDCHF=X"), ("EURCHF=X", "NZDCHF=X"),
    ("EURAUD=X", "GBPAUD=X"), ("EURNZD=X", "GBPNZD=X"), ("EURCAD=X", "GBPCAD=X"), ("AUDNZD=X", "AUDCAD=X"),
    ("CADCHF=X", "NZDCHF=X"), ("GBPJPY=X", "CHFJPY=X"), ("USDJPY=X", "CHFJPY=X"), ("NZDJPY=X", "CADJPY=X")
]

COPPIE_COMMODITY = [
    ("GC=F", "SI=F"), ("GC=F", "PL=F"), ("GC=F", "PA=F"), ("GC=F", "HG=F"),
    ("SI=F", "PL=F"), ("SI=F", "HG=F"), ("PL=F", "PA=F"), ("HG=F", "CL=F"),
    ("CL=F", "BZ=F"), ("CL=F", "NG=F"), ("CL=F", "HO=F"), ("CL=F", "RB=F"),
    ("ZC=F", "ZW=F"), ("ZC=F", "ZS=F"), ("ZW=F", "ZS=F"), ("KC=F", "SB=F")
]

FINESTRA = 48
SOGLIA_USCITA = 0.20
STOP_LOSS_Z = 3.2
RANGE_LIMITE = 0.0015
ALLOCAZIONE_TRADE = 0.16
MAX_POSIZIONI = 4
VOLUME_MINIMO_CRYPTO = 5_000_000

BTC_LOTTO_USD = 500.0
BTC_MAX_LOTTI = 8
BTC_TARGET_PCT = 0.0010
BTC_STEP_CALO = 0.0010

SOGLIA_INDICE_CALCIO = 1.80
CAMPIONATI_CALCIO = {
    "Serie A": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/it.1.json",
    "Serie B": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/it.2.json",
    "Premier League": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/en.1.json",
    "La Liga": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/es.1.json",
    "Bundesliga": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/de.1.json",
    "Ligue 1": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/fr.1.json",
}

def invia_telegram(messaggio):
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        requests.post(url, json={"chat_id": chat_id, "text": messaggio, "parse_mode": "HTML"}, timeout=10)
    except Exception:
        pass

def calcola_commissioni(volume_30gg):
    if volume_30gg >= 10_000_000:
        return "VIP 4", 0.0002, 0.0004
    elif volume_30gg >= 5_000_000:
        return "VIP 3", 0.0004, 0.0005
    elif volume_30gg >= 1_000_000:
        return "VIP 2", 0.0006, 0.00075
    elif volume_30gg >= 250_000:
        return "VIP 1", 0.0008, 0.0009
    return "Base", 0.0010, 0.0010

def carica_wallet():
    default_wallet = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "volume_30gg_usd": 0.0,
        "commissioni_totali_usd": 0.0,
        "ordini_limite": [],
        "posizioni_aperte": [],
        "storico_trade": [],
        "btc_lotti": [],
        "btc_trade_completati": 0,
        "btc_profitto_totale": 0.0,
        "calcio_alert_inviati": [],
        "storico_equity": [],
        "log": []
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
    with open(WALLET_FILE, "w") as f:
        json.dump(wallet, f, indent=2)

def aggiungi_log(wallet, messaggio):
    ora = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
    wallet["log"].insert(0, f"[{ora}] {messaggio}")
    wallet["log"] = wallet["log"][:50]

def get_serie(exchange, simbolo, mercato, risolvi_fn=None):
    try:
        if mercato == "CRYPTO":
            sym = risolvi_fn(simbolo) if risolvi_fn else simbolo
            ohlcv = exchange.fetch_ohlcv(sym, timeframe="15m", limit=150)
            df = pd.DataFrame(ohlcv, columns=["ts", "o", "h", "l", "c", "v"])
            return df["c"]
        else:
            df = yf.download(simbolo, period="5d", interval="15m", progress=False)
            if df.empty:
                return None
            close = df["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            return close.dropna().tail(150).reset_index(drop=True)
    except Exception:
        return None

def analisi_calcio_2_1(wallet):
    ora_utc = datetime.now(timezone.utc)
    if ora_utc.hour == 0 and ora_utc.minute < 35:
        riepilogo = []
        for nome_camp, url in CAMPIONATI_CALCIO.items():
            try:
                r = requests.get(url, timeout=10)
                if r.status_code != 200:
                    continue
                matches = r.json().get("matches", [])
                giocate = [m for m in matches if m.get("score", {}).get("ft")]
                if len(giocate) < 10:
                    continue
                tot = len(giocate)
                c_2_1 = sum(1 for m in giocate if m["score"]["ft"] == [2, 1])
                c_1_2 = sum(1 for m in giocate if m["score"]["ft"] == [1, 2])
                pct_tot = ((c_2_1 + c_1_2) / tot) * 100
                riepilogo.append(f"• <b>{nome_camp}</b>: {c_2_1 + c_1_2}/{tot} ({pct_tot:.1f}%)")
            except Exception:
                continue
        if riepilogo:
            msg = "📊 <b>REPORT CALCIO 24H — FREQUENZA 2-1</b>\n\n" + "\n".join(riepilogo)
            invia_telegram(msg)
            aggiungi_log(wallet, f"⚽ Alert Calcio 24h inviato ({len(riepilogo)} campionati)")

    for nome_camp, url in CAMPIONATI_CALCIO.items():
        try:
            r = requests.get(url, timeout=10)
            if r.status_code != 200:
                continue
            matches = r.json().get("matches", [])
            giocate = [m for m in matches if m.get("score", {}).get("ft")]
            if len(giocate) < 15:
                continue

            tot_lega = len(giocate)
            tot_2_1_lega = sum(1 for m in giocate if m["score"]["ft"] in ([2, 1], [1, 2]))
            media_lega = tot_2_1_lega / tot_lega if tot_lega > 0 else 0.085

            stats_squadre = {}
            for m in giocate:
                t1, t2 = m["team1"], m["team2"]
                s1, s2 = m["score"]["ft"]
                for t in (t1, t2):
                    stats_squadre.setdefault(t, {"g": 0, "n21": 0, "rit": 0})
                stats_squadre[t1]["g"] += 1
                stats_squadre[t2]["g"] += 1
                if [s1, s2] in ([2, 1], [1, 2]):
                    stats_squadre[t1]["n21"] += 1
                    stats_squadre[t2]["n21"] += 1
                    stats_squadre[t1]["rit"] = 0
                    stats_squadre[t2]["rit"] = 0
                else:
                    stats_squadre[t1]["rit"] += 1
                    stats_squadre[t2]["rit"] += 1

            for squadra, st_sq in stats_squadre.items():
                if st_sq["g"] < 6:
                    continue
                freq_sq = st_sq["n21"] / st_sq["g"]
                if freq_sq == 0:
                    continue
                ritardo_atteso = 1.0 / freq_sq
                indice = (st_sq["rit"] / ritardo_atteso) * (freq_sq / max(media_lega, 0.01))
                chiave_alert = f"{nome_camp}_{squadra}_{st_sq['g']}"
                if indice >= SOGLIA_INDICE_CALCIO and chiave_alert not in wallet["calcio_alert_inviati"]:
                    msg = (
                        f"⚽🔥 <b>ALERT STATISTICO 2-1</b>\n"
                        f"Campionato: <b>{nome_camp}</b>\n"
                        f"Squadra: <b>{squadra}</b>\n"
                        f"Indice Ritardo/Frequenza: <b>{indice:.2f}x</b>\n"
                        f"Ritardo attuale: <b>{st_sq['rit']} partite</b> (Storico 2-1: {st_sq['n21']}/{st_sq['g']})"
                    )
                    invia_telegram(msg)
                    wallet["calcio_alert_inviati"].append(chiave_alert)
                    wallet["calcio_alert_inviati"] = wallet["calcio_alert_inviati"][-200:]
                    aggiungi_log(wallet, f"⚽ Alert Calcio inviato: {squadra} ({indice:.2f}x)")
        except Exception:
            continue

def esegui_ciclo():
    wallet = carica_wallet()
    exchange = ccxt.kraken({"enableRateLimit": True})
    tickers_exchange = {}
    try:
        tickers_exchange = exchange.fetch_tickers()
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Avviso connessione Exchange: {str(e)[:60]}")

    def risolvi_simbolo_kraken(simbolo):
        if simbolo in tickers_exchange:
            return simbolo
        alt = simbolo.replace("/USDT", "/USD")
        if alt in tickers_exchange:
            return alt
        return simbolo

    vip_livello, fee_maker, fee_taker = calcola_commissioni(wallet["volume_30gg_usd"])

    # --- MODULO SCALPER BTC ---
    prezzo_btc_attuale = 0.0
    try:
        simbolo_btc = risolvi_simbolo_kraken("BTC/USDT")
        ohlcv_btc = exchange.fetch_ohlcv(simbolo_btc, timeframe="1m", limit=5)
        prezzo_btc_attuale = float(ohlcv_btc[-1][4])

        lotti_rimasti = []
        for lotto in wallet["btc_lotti"]:
            if prezzo_btc_attuale >= lotto["target_price"]:
                ricavo_lordo = lotto["qty"] * prezzo_btc_attuale
                fee_uscita = ricavo_lordo * fee_maker
                ricavo_netto = ricavo_lordo - fee_uscita
                profitto_netto = ricavo_netto - lotto["costo_usd"]

                wallet["capitale_disponibile"] += ricavo_netto
                wallet["volume_30gg_usd"] += ricavo_lordo
                wallet["commissioni_totali_usd"] += fee_uscita
                wallet["btc_trade_completati"] += 1
                wallet["btc_profitto_totale"] += profitto_netto

                aggiungi_log(
                    wallet,
                    f"⚡ CHIUSO LOTTO BTC #{wallet['btc_trade_completati']}/1000 @ ${prezzo_btc_attuale:,.2f} | Netto: ${profitto_netto:+.2f}"
                )
            else:
                lotti_rimasti.append(lotto)
        wallet["btc_lotti"] = lotti_rimasti

        num_lotti = len(wallet["btc_lotti"])
        if num_lotti < BTC_MAX_LOTTI and wallet["capitale_disponibile"] >= BTC_LOTTO_USD:
            compra_nuovo = False
            if num_lotti == 0:
                compra_nuovo = True
            else:
                ultimo_prezzo = wallet["btc_lotti"][-1]["entry_price"]
                if prezzo_btc_attuale <= ultimo_prezzo * (1.0 - BTC_STEP_CALO):
                    compra_nuovo = True

            if compra_nuovo:
                fee_ingresso = BTC_LOTTO_USD * fee_maker
                importo_netto = BTC_LOTTO_USD - fee_ingresso
                qty_btc = importo_netto / prezzo_btc_attuale
                target_price = prezzo_btc_attuale * (1.0 + BTC_TARGET_PCT + (fee_maker * 2))

                wallet["capitale_disponibile"] -= BTC_LOTTO_USD
                wallet["volume_30gg_usd"] += BTC_LOTTO_USD
                wallet["commissioni_totali_usd"] += fee_ingresso
                wallet["btc_lotti"].append({
                    "entry_price": prezzo_btc_attuale,
                    "target_price": round(target_price, 2),
                    "qty": qty_btc,
                    "costo_usd": BTC_LOTTO_USD,
                    "ora": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
                })
                aggiungi_log(wallet, f"🟢 ACQUISTO BTC @ ${prezzo_btc_attuale:,.2f} -> Target @ ${target_price:,.2f}")
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Errore modulo BTC Scalper: {str(e)[:60]}")

    # --- MODULO ARBITRAGGIO STATISTICO 80 COPPIE ---
    tutte_le_coppie = (
        [(a, b, "CRYPTO") for a, b in COPPIE_CRYPTO] +
        [(a, b, "FOREX") for a, b in COPPIE_FOREX] +
        [(a, b, "COMMODITY") for a, b in COPPIE_COMMODITY]
    )

    mercati_attivi = {}
    for sym_a, sym_b, mercato in tutte_le_coppie:
        sa = get_serie(exchange, sym_a, mercato, risolvi_simbolo_kraken)
        sb = get_serie(exchange, sym_b, mercato, risolvi_simbolo_kraken)
        if sa is None or sb is None or len(sa) < FINESTRA or len(sb) < FINESTRA:
            continue
        min_len = min(len(sa), len(sb))
        sa, sb = sa.tail(min_len).reset_index(drop=True), sb.tail(min_len).reset_index(drop=True)

        norm_a = sa / sa.iloc[0]
        norm_b = sb / sb.iloc[0]
        spread = norm_a - norm_b
        z_series = (spread - spread.rolling(FINESTRA).mean()) / spread.rolling(FINESTRA).std()
        z_attuale = float(z_series.iloc[-1])
        if np.isnan(z_attuale):
            continue

        try:
            _, p_val, _ = coint(sa, sb)
        except Exception:
            p_val = 1.0

        mercati_attivi[f"{sym_a}|{sym_b}"] = {
            "sym_a": sym_a, "sym_b": sym_b, "mercato": mercato,
            "pa": float(sa.iloc[-1]), "pb": float(sb.iloc[-1]),
            "z": z_attuale, "p_val": float(p_val)
        }

    nuovi_ordini_limite = []
    for ordine in wallet["ordini_limite"]:
        key = f"{ordine['sym_a']}|{ordine['sym_b']}"
        dati = mercati_attivi.get(key)
        if not dati:
            continue
        eseguito = False
        if ordine["direzione"] == "SHORT_SPREAD" and dati["z"] >= ordine["z_target"]:
            eseguito = True
        elif ordine["direzione"] == "LONG_SPREAD" and dati["z"] <= ordine["z_target"]:
            eseguito = True

        if eseguito and len(wallet["posizioni_aperte"]) < MAX_POSIZIONI and wallet["capitale_disponibile"] >= ordine["allocazione"]:
            fee = ordine["allocazione"] * fee_maker
            wallet["capitale_disponibile"] -= ordine["allocazione"]
            wallet["volume_30gg_usd"] += ordine["allocazione"]
            wallet["commissioni_totali_usd"] += fee
            wallet["posizioni_aperte"].append({
                "coppia": f"{ordine['sym_a']} vs {ordine['sym_b']}",
                "sym_a": ordine["sym_a"], "sym_b": ordine["sym_b"],
                "mercato": ordine["mercato"], "direzione": ordine["direzione"],
                "pa_ingresso": dati["pa"], "pb_ingresso": dati["pb"],
                "z_ingresso": dati["z"], "allocazione": ordine["allocazione"] - fee,
                "ora_ingresso": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
            })
            aggiungi_log(wallet, f"✅ ESEGUITO LIMITE: {ordine['sym_a']}/{ordine['sym_b']} (Z={dati['z']:.2f})")
        else:
            nuovi_ordini_limite.append(ordine)
    wallet["ordini_limite"] = nuovi_ordini_limite

    posizioni_rimaste = []
    for pos in wallet["posizioni_aperte"]:
        key = f"{pos['sym_a']}|{pos['sym_b']}"
        dati = mercati_attivi.get(key)
        if not dati:
            posizioni_rimaste.append(pos)
            continue

        chiudi = False
        motivo = ""
        if abs(dati["z"]) <= SOGLIA_USCITA:
            chiudi = True
            motivo = "Take Profit (Ritorno alla media)"
        elif abs(dati["z"]) >= STOP_LOSS_Z:
            chiudi = True
            motivo = "Stop Loss (Divergenza)"

        if chiudi:
            ret_a = (dati["pa"] - pos["pa_ingresso"]) / pos["pa_ingresso"]
            ret_b = (dati["pb"] - pos["pb_ingresso"]) / pos["pb_ingresso"]
            pnl_pct = (ret_b - ret_a) if pos["direzione"] == "SHORT_SPREAD" else (ret_a - ret_b)
            valore_lordo = pos["allocazione"] * (1 + pnl_pct)
            fee = max(valore_lordo, 0) * fee_taker
            valore_netto = max(valore_lordo - fee, 0)
            pnl_usd = valore_netto - pos["allocazione"]

            wallet["capitale_disponibile"] += valore_netto
            wallet["volume_30gg_usd"] += abs(valore_lordo)
            wallet["commissioni_totali_usd"] += fee
            wallet["storico_trade"].insert(0, {
                "coppia": pos["coppia"], "mercato": pos["mercato"],
                "direzione": pos["direzione"], "pnl_usd": round(pnl_usd, 2),
                "motivo": motivo, "ora_chiusura": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
            })
            aggiungi_log(wallet, f"💰 CHIUSA {pos['coppia']}: ${pnl_usd:+.2f} ({motivo})")
        else:
            posizioni_rimaste.append(pos)
    wallet["posizioni_aperte"] = posizioni_rimaste

    coint_count = sum(1 for d in mercati_attivi.values() if d["p_val"] < 0.05)
    for key, dati in sorted(mercati_attivi.items(), key=lambda x: abs(x[1]["z"]), reverse=True):
        if len(wallet["posizioni_aperte"]) + len(wallet["ordini_limite"]) >= MAX_POSIZIONI:
            break
        if dati["p_val"] >= 0.05 or abs(dati["z"]) < 1.75:
            continue
        if any(p["coppia"] == f"{dati['sym_a']} vs {dati['sym_b']}" for p in wallet["posizioni_aperte"]):
            continue
        if any(o["sym_a"] == dati["sym_a"] and o["sym_b"] == dati["sym_b"] for o in wallet["ordini_limite"]):
            continue

        if dati["mercato"] == "CRYPTO":
            sym_a_ex = risolvi_simbolo_kraken(dati["sym_a"])
            sym_b_ex = risolvi_simbolo_kraken(dati["sym_b"])
            vol_a = tickers_exchange.get(sym_a_ex, {}).get("quoteVolume", 0) or 0
            vol_b = tickers_exchange.get(sym_b_ex, {}).get("quoteVolume", 0) or 0
            if vol_a < VOLUME_MINIMO_CRYPTO or vol_b < VOLUME_MINIMO_CRYPTO:
                continue

        alloc = wallet["capitale_disponibile"] * ALLOCAZIONE_TRADE
        if alloc < 100:
            continue

        direzione = "SHORT_SPREAD" if dati["z"] > 0 else "LONG_SPREAD"
        z_target = dati["z"] + 0.15 if dati["z"] > 0 else dati["z"] - 0.15
        wallet["ordini_limite"].append({
            "sym_a": dati["sym_a"], "sym_b": dati["sym_b"], "mercato": dati["mercato"],
            "direzione": direzione, "z_target": round(z_target, 2), "allocazione": round(alloc, 2)
        })
        aggiungi_log(wallet, f"⏳ ORDINE LIMITE: {dati['sym_a']}/{dati['sym_b']} ({direzione} @ Z={z_target:.2f})")

    analisi_calcio_2_1(wallet)

    # --- REGISTRAZIONE CURVA EQUITY ---
    valore_lotti_btc = (
        sum(lotto.get("qty", 0) * prezzo_btc_attuale for lotto in wallet.get("btc_lotti", []))
        if prezzo_btc_attuale > 0
        else sum(lotto.get("costo_usd", 0) for lotto in wallet.get("btc_lotti", []))
    )
    capitale_in_coppie = sum(p.get("allocazione", 0) for p in wallet.get("posizioni_aperte", []))
    equity_totale = round(wallet.get("capitale_disponibile", 0) + valore_lotti_btc + capitale_in_coppie, 2)

    wallet.setdefault("storico_equity", []).append({
        "ts": datetime.now(timezone.utc).strftime("%d/%m %H:%M"),
        "equity": equity_totale
    })
    wallet["storico_equity"] = wallet["storico_equity"][-500:]

    aggiungi_log(
        wallet,
        f"Scan {len(mercati_attivi)} coppie: {coint_count} coint. | BTC Scalp: {wallet['btc_trade_completati']}/1000 | VIP: {vip_livello} ({fee_maker*100:.3f}%)"
    )
    salva_wallet(wallet)

if __name__ == "__main__":
    esegui_ciclo()
