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

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

COPPIE_CRYPTO = [
    ("BTC/USDT", "ETH/USDT"), ("BTC/USDT", "SOL/USDT"), ("BTC/USDT", "AVAX/USDT"), ("BTC/USDT", "ADA/USDT"),
    ("ETH/USDT", "SOL/USDT"), ("ETH/USDT", "AVAX/USDT"), ("ETH/USDT", "DOT/USDT"), ("ETH/USDT", "ADA/USDT"),
    ("SOL/USDT", "AVAX/USDT"), ("SOL/USDT", "NEAR/USDT"), ("SOL/USDT", "SUI/USDT"), ("AVAX/USDT", "NEAR/USDT"),
    ("AVAX/USDT", "DOT/USDT"), ("ADA/USDT", "XRP/USDT"), ("ADA/USDT", "DOT/USDT"), ("XRP/USDT", "XLM/USDT"),
    ("LINK/USDT", "DOT/USDT"), ("LINK/USDT", "UNI/USDT"), ("LINK/USDT", "AAVE/USDT"), ("UNI/USDT", "AAVE/USDT"),
    ("ARB/USDT", "OP/USDT"), ("ARB/USDT", "POL/USDT"), ("OP/USDT", "POL/USDT"), ("ARB/USDT", "ETH/USDT"),
    ("RENDER/USDT", "FET/USDT"), ("NEAR/USDT", "FET/USDT"), ("DOGE/USDT", "SHIB/USDT"), ("LTC/USDT", "BCH/USDT"),
    ("INJ/USDT", "SEI/USDT"), ("APT/USDT", "SUI/USDT"), ("TIA/USDT", "ATOM/USDT"), ("FIL/USDT", "HBAR/USDT")
]

COPPIE_FOREX = [
    ("EURUSD=X", "GBPUSD=X"), ("AUDUSD=X", "NZDUSD=X"), ("EURUSD=X", "USDCHF=X"), ("USDJPY=X", "EURJPY=X"),
    ("GBPJPY=X", "EURJPY=X"), ("AUDJPY=X", "NZDJPY=X"), ("USDCAD=X", "AUDUSD=X"), ("EURGBP=X", "EURCHF=X"),
    ("GBPUSD=X", "USDCHF=X"), ("AUDUSD=X", "EURUSD=X"), ("NZDUSD=X", "EURUSD=X"), ("USDCAD=X", "USDCHF=X"),
    ("CADJPY=X", "USDJPY=X"), ("CHFJPY=X", "EURJPY=X"), ("EURAUD=X", "GBPAUD=X"), ("EURNZD=X", "GBPNZD=X"),
    ("EURCAD=X", "GBPCAD=X"), ("AUDCAD=X", "NZDCAD=X"), ("AUDCHF=X", "NZDCHF=X"), ("GBPCHF=X", "USDCHF=X"),
    ("EURSEK=X", "EURNOK=X"), ("USDSEK=X", "USDNOK=X"), ("USDMXN=X", "USDCAD=X"), ("USDSGD=X", "USDJPY=X"),
    ("EURSGD=X", "EURUSD=X"), ("GBPSGD=X", "GBPUSD=X"), ("AUDSGD=X", "AUDUSD=X"), ("NZDSGD=X", "NZDUSD=X"),
    ("CADCHF=X", "USDCHF=X"), ("GBPAUD=X", "AUDUSD=X"), ("EURJPY=X", "USDCHF=X"), ("GBPUSD=X", "AUDUSD=X")
]

COPPIE_COMMODITIES = [
    ("GC=F", "SI=F"), ("GC=F", "PL=F"), ("SI=F", "PL=F"), ("PL=F", "PA=F"),
    ("GC=F", "HG=F"), ("CL=F", "BZ=F"), ("CL=F", "RB=F"), ("BZ=F", "RB=F"),
    ("CL=F", "NG=F"), ("ZW=F", "ZC=F"), ("ZC=F", "ZS=F"), ("ZW=F", "ZS=F"),
    ("KC=F", "SB=F"), ("KC=F", "CC=F"), ("SB=F", "CT=F"), ("HG=F", "SI=F")
]

FINESTRA = 48
SOGLIA_USCITA = 0.20
STOP_LOSS_Z = 3.2
RANGE_LIMITE = 0.0015
ALLOCAZIONE_TRADE = 0.16
MAX_POSIZIONI = 4
VOLUME_MINIMO_CRYPTO = 5_000_000
MAX_CICLI_PENDENTE = 4

BTC_LOTTO_USD = 500.0
BTC_MAX_LOTTI = 8
BTC_TARGET_PCT = 0.0010
BTC_STEP_CALO = 0.0010
BTC_OBIETTIVO_OPS = 1000

CAMPIONATI_CALCIO = {
    "Serie A": "I1",
    "Premier League": "E0",
    "La Liga": "SP1",
    "Bundesliga": "D1",
    "Ligue 1": "F1",
}
STAGIONI_CALCIO = ["2627", "2526", "2425", "2324", "2223", "2122"]
SOGLIA_INDICE_RITARDO_ALERT = 1.80


def invia_telegram(messaggio):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        requests.post(
            url,
            json={"chat_id": TELEGRAM_CHAT_ID, "text": messaggio, "parse_mode": "HTML"},
            timeout=10,
        )
    except Exception:
        pass


def get_livello_vip(volume_totale):
    if volume_totale >= 5_000_000:
        return "Istituzionale ECN", 0.000025, 1.60
    elif volume_totale >= 1_000_000:
        return "VIP 3", 0.00010, 1.65
    elif volume_totale >= 250_000:
        return "VIP 2", 0.00030, 1.70
    elif volume_totale >= 50_000:
        return "VIP 1", 0.00060, 1.75
    else:
        return "Base", 0.00100, 1.80


def carica_wallet():
    default = {
        "capitale_iniziale": 10000.0,
        "liquidita": 10000.0,
        "volume_scambiato_usd": 0.0,
        "ordini_pendenti": [],
        "posizioni_aperte": [],
        "storico_chiusi": [],
        "btc_scalp_lotti": [],
        "btc_scalp_completate": 0,
        "btc_scalp_pnl": 0.0,
        "ultimo_alert_calcio": {},
        "log": [],
        "ultimo_aggiornamento": "",
    }
    if os.path.exists(WALLET_FILE):
        try:
            with open(WALLET_FILE, "r", encoding="utf-8") as f:
                w = json.load(f)
            if "btc_lotti_aperti" in w and "btc_scalp_lotti" not in w:
                w["btc_scalp_lotti"] = w.pop("btc_lotti_aperti")
            if "btc_ops_completate" in w and "btc_scalp_completate" not in w:
                w["btc_scalp_completate"] = w.pop("btc_ops_completate")
            if "btc_pnl_totale" in w and "btc_scalp_pnl" not in w:
                w["btc_scalp_pnl"] = w.pop("btc_pnl_totale")
            for k, v in default.items():
                w.setdefault(k, v)
            return w
        except Exception:
            pass
    return default


def salva_wallet(wallet):
    wallet["ultimo_aggiornamento"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with open(WALLET_FILE, "w", encoding="utf-8") as f:
        json.dump(wallet, f, indent=2)


def aggiungi_log(wallet, msg):
    ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
    wallet["log"].insert(0, f"[{ts}] {msg}")
    wallet["log"] = wallet["log"][:60]


def controlla_alert_calcio(wallet):
    oggi_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    alert_inviati = wallet.get("ultimo_alert_calcio", {})

    for nome_camp, codice in CAMPIONATI_CALCIO.items():
        if alert_inviati.get(codice) == oggi_str:
            continue

        frames = []
        for stg in STAGIONI_CALCIO:
            url = f"https://www.football-data.co.uk/mmz4281/{stg}/{codice}.csv"
            try:
                d = pd.read_csv(url, encoding="latin1")
                if {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(d.columns):
                    sub = d[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]].dropna().copy()
                    sub["Stagione"] = f"20{stg[:2]}/{stg[2:]}"
                    frames.append(sub)
            except Exception:
                continue

        if not frames:
            continue

        df_c = pd.concat(frames, ignore_index=True)
        df_c["Data_dt"] = pd.to_datetime(df_c["Date"], dayfirst=True, errors="coerce")
        df_c = df_c.sort_values("Data_dt").reset_index(drop=True)

        squadre_2627 = sorted(df_c[df_c["Stagione"] == "2026/27"]["HomeTeam"].unique().tolist())
        if not squadre_2627:
            continue

        migliore = None
        for sq in squadre_2627:
            partite_sq = df_c[(df_c["HomeTeam"] == sq) | (df_c["AwayTeam"] == sq)].reset_index(drop=True)
            if len(partite_sq) < 30:
                continue

            ritardo = 0
            ritardi_storici = []
            for _, r in partite_sq.iterrows():
                hg, ag = int(r["FTHG"]), int(r["FTAG"])
                in_casa = r["HomeTeam"] == sq
                vince_2_1 = (in_casa and hg == 2 and ag == 1) or (not in_casa and ag == 2 and hg == 1)
                if vince_2_1:
                    ritardi_storici.append(ritardo)
                    ritardo = 0
                else:
                    ritardo += 1

            rit_medio = float(np.mean(ritardi_storici)) if ritardi_storici else float(len(partite_sq))
            indice = round(ritardo / rit_medio, 2) if rit_medio > 0 else 0.0

            if indice >= SOGLIA_INDICE_RITARDO_ALERT:
                if migliore is None or indice > migliore["indice"]:
                    migliore = {
                        "squadra": sq,
                        "ritardo": ritardo,
                        "media": round(rit_medio, 1),
                        "indice": indice,
                    }

        if migliore is not None:
            msg = (
                f"⚽ <b>ALERT RITARDO 2-1 ({nome_camp})</b>\n"
                f"Squadra: <b>{migliore['squadra']}</b>\n"
                f"Ritardo attuale: <b>{migliore['ritardo']} partite</b> (Media: {migliore['media']})\n"
                f"Indice pressione: <b>{migliore['indice']}x</b>"
            )
            invia_telegram(msg)
            aggiungi_log(wallet, f"⚽ Alert 2-1 {nome_camp}: {migliore['squadra']} ({migliore['indice']}x)")
            alert_inviati[codice] = oggi_str

    wallet["ultimo_alert_calcio"] = alert_inviati


def esegui_ciclo():
    wallet = carica_wallet()
    livello_vip, comm_attuale, soglia_ingresso = get_livello_vip(wallet["volume_scambiato_usd"])

    exchange = ccxt.bybit({"enableRateLimit": True})
    tickers_bybit = {}
    try:
        tickers_bybit = exchange.fetch_tickers()
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Avviso connessione Bybit: {str(e)[:60]}")

    # MODULO A: SCALPER BTC 1.000 OPERAZIONI (+0,10%)
    try:
        ohlcv_btc_1m = exchange.fetch_ohlcv("BTC/USDT", timeframe="1m", limit=20)
        if ohlcv_btc_1m:
            prezzo_btc_attuale = float(ohlcv_btc_1m[-1][4])
            max_recente = max(float(c[2]) for c in ohlcv_btc_1m[-15:])
            min_recente = min(float(c[3]) for c in ohlcv_btc_1m[-15:])

            lotti_rimasti = []
            vendite_eseguite = 0
            pnl_sessione_btc = 0.0

            for lotto in wallet["btc_scalp_lotti"]:
                target_sell = lotto["prezzo_vendita"]
                if max_recente >= target_sell or prezzo_btc_attuale >= target_sell:
                    prezzo_esec = max(target_sell, prezzo_btc_attuale)
                    valore_vendita = lotto["qty_btc"] * prezzo_esec
                    comm_v = valore_vendita * comm_attuale
                    pnl_lotto = valore_vendita - lotto["valore_usd"] - lotto["comm_acq"] - comm_v

                    wallet["liquidita"] += (valore_vendita - comm_v)
                    wallet["volume_scambiato_usd"] += valore_vendita
                    wallet["btc_scalp_completate"] += 1
                    wallet["btc_scalp_pnl"] = round(wallet["btc_scalp_pnl"] + pnl_lotto, 4)
                    vendite_eseguite += 1
                    pnl_sessione_btc += pnl_lotto

                    wallet["storico_chiusi"].insert(0, {
                        "Coppia": "BTC/USDT (Scalp +0.10%)",
                        "Direzione": "BUY -> SELL",
                        "Motivo": f"TARGET +0.10% (#{wallet['btc_scalp_completate']})",
                        "PnL Netto ($)": round(pnl_lotto, 3),
                        "Rendimento %": round((pnl_lotto / lotto["valore_usd"]) * 100, 3),
                        "Chiusura": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
                    })
                else:
                    lotti_rimasti.append(lotto)

            wallet["btc_scalp_lotti"] = lotti_rimasti
            if vendite_eseguite > 0:
                msg_btc = (
                    f"⚡ <b>BTC SCALP</b>: Chiusi {vendite_eseguite} lotti a +0,10% "
                    f"(PnL: <b>{pnl_sessione_btc:+.2f}$</b>) | Totale: {wallet['btc_scalp_completate']}/{BTC_OBIETTIVO_OPS}"
                )
                aggiungi_log(wallet, f"⚡ BTC SCALP: Chiusi {vendite_eseguite} lotti ({pnl_sessione_btc:+.2f}$)")
                invia_telegram(msg_btc)

            livello_vip, comm_attuale, soglia_ingresso = get_livello_vip(wallet["volume_scambiato_usd"])

            if len(wallet["btc_scalp_lotti"]) < BTC_MAX_LOTTI and wallet["liquidita"] >= (BTC_LOTTO_USD * 1.01):
                compra_nuovo = False
                if len(wallet["btc_scalp_lotti"]) == 0:
                    compra_nuovo = True
                else:
                    ultimo_prezzo_acq = wallet["btc_scalp_lotti"][-1]["prezzo_acquisto"]
                    if prezzo_btc_attuale <= ultimo_prezzo_acq * (1 - BTC_STEP_CALO) or min_recente <= ultimo_prezzo_acq * (1 - BTC_STEP_CALO):
                        compra_nuovo = True

                if compra_nuovo:
                    comm_a = BTC_LOTTO_USD * comm_attuale
                    qty_btc = BTC_LOTTO_USD / prezzo_btc_attuale
                    target_v = round(prezzo_btc_attuale * (1 + BTC_TARGET_PCT), 2)

                    wallet["liquidita"] -= (BTC_LOTTO_USD + comm_a)
                    wallet["volume_scambiato_usd"] += BTC_LOTTO_USD
                    wallet["btc_scalp_lotti"].append({
                        "prezzo_acquisto": round(prezzo_btc_attuale, 2),
                        "prezzo_vendita": target_v,
                        "qty_btc": round(qty_btc, 6),
                        "valore_usd": BTC_LOTTO_USD,
                        "comm_acq": round(comm_a, 4),
                        "ora": datetime.now(timezone.utc).strftime("%H:%M UTC")
                    })
                    aggiungi_log(wallet, f"🟢 ACQUISTO BTC @ ${prezzo_btc_attuale:,.2f} -> Target @ ${target_v:,.2f}")
    except Exception as e:
        aggiungi_log(wallet, f"⚠️ Errore modulo BTC Scalper: {str(e)[:60]}")

    # MODULO B: PAIRS TRADING MULTI-MERCATO (80 COPPIE)
    cache_crypto = {}
    cache_yf = {}

    def get_serie(simbolo, mercato):
        if mercato == "CRYPTO":
            if simbolo not in cache_crypto:
                raw = exchange.fetch_ohlcv(simbolo, timeframe="15m", limit=FINESTRA + 15)
                if not raw or len(raw) < FINESTRA + 5:
                    return None
                cache_crypto[simbolo] = pd.DataFrame(raw, columns=["ts", "o", "h", "l", "c", "v"])
            return cache_crypto[simbolo]
        else:
            if simbolo not in cache_yf:
                df_y = yf.download(simbolo, period="5d", interval="15m", progress=False)
                if df_y is None or df_y.empty or len(df_y) < FINESTRA + 5:
                    return None
                if isinstance(df_y.columns, pd.MultiIndex):
                    df_y.columns = df_y.columns.get_level_values(0)
                df_y = df_y.rename(columns={"Open": "o", "High": "h", "Low": "l", "Close": "c", "Volume": "v"})
                cache_yf[simbolo] = df_y.dropna()
            return cache_yf[simbolo]

    pendenti_rimasti = []
    for ordine in wallet["ordini_pendenti"]:
        cicli_attesa = ordine.get("cicli_attesa", 0) + 1
        try:
            df_a = get_serie(ordine["simbolo_a"], ordine["mercato"])
            df_b = get_serie(ordine["simbolo_b"], ordine["mercato"])
            if df_a is None or df_b is None:
                if cicli_attesa < MAX_CICLI_PENDENTE:
                    ordine["cicli_attesa"] = cicli_attesa
                    pendenti_rimasti.append(ordine)
                continue

            min_a, max_a = float(df_a["l"].iloc[-2:].min()), float(df_a["h"].iloc[-2:].max())
            min_b, max_b = float(df_b["l"].iloc[-2:].min()), float(df_b["h"].iloc[-2:].max())

            eseguito_a = (min_a <= ordine["prezzo_limite_a"]) if ordine["lato_a"] == "BUY" else (max_a >= ordine["prezzo_limite_a"])
            eseguito_b = (min_b <= ordine["prezzo_limite_b"]) if ordine["lato_b"] == "BUY" else (max_b >= ordine["prezzo_limite_b"])

            if eseguito_a and eseguito_b:
                costo_tot = ordine["valore_usd"] * 2
                comm = costo_tot * comm_attuale
                if wallet["liquidita"] >= (costo_tot + comm):
                    wallet["liquidita"] -= (costo_tot + comm)
                    wallet["volume_scambiato_usd"] += costo_tot
                    ordine["commissioni_pagate"] = round(comm, 4)
                    ordine["data_apertura"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
                    ordine.pop("cicli_attesa", None)
                    wallet["posizioni_aperte"].append(ordine)
                    msg_open = f"✅ <b>ESEGUITO PAIRS</b> [{ordine['mercato']}] {ordine['coppia']} ({ordine['direzione']})"
                    aggiungi_log(wallet, f"✅ ESEGUITO LIMITE [{ordine['mercato']}] {ordine['coppia']}")
                    invia_telegram(msg_open)
            elif cicli_attesa < MAX_CICLI_PENDENTE:
                ordine["cicli_attesa"] = cicli_attesa
                pendenti_rimasti.append(ordine)
            else:
                aggiungi_log(wallet, f"⏳ Ordine scaduto: {ordine['coppia']}")
        except Exception:
            if cicli_attesa < MAX_CICLI_PENDENTE:
                ordine["cicli_attesa"] = cicli_attesa
                pendenti_rimasti.append(ordine)

    wallet["ordini_pendenti"] = pendenti_rimasti

    ancora_aperte = []
    for pos in wallet["posizioni_aperte"]:
        try:
            df_a = get_serie(pos["simbolo_a"], pos["mercato"])
            df_b = get_serie(pos["simbolo_b"], pos["mercato"])
            if df_a is None or df_b is None:
                ancora_aperte.append(pos)
                continue

            min_len = min(len(df_a), len(df_b))
            sa = df_a["c"].iloc[-min_len:].reset_index(drop=True)
            sb = df_b["c"].iloc[-min_len:].reset_index(drop=True)

            norm_a = (sa / sa.iloc[0]) * 100
            norm_b = (sb / sb.iloc[0]) * 100
            spread = norm_a - norm_b
            std_val = spread.rolling(FINESTRA).std().iloc[-1]
            if pd.isna(std_val) or std_val == 0:
                ancora_aperte.append(pos)
                continue
            z = float((spread.iloc[-1] - spread.rolling(FINESTRA).mean().iloc[-1]) / std_val)

            pa, pb = float(sa.iloc[-1]), float(sb.iloc[-1])
            chiudi = False
            motivo = ""
            if abs(z) >= STOP_LOSS_Z:
                chiudi = True
                motivo = f"STOP-LOSS (Z={z:.2f})"
            elif pos["direzione"] == "SHORT_SPREAD" and z <= SOGLIA_USCITA:
                chiudi = True
                motivo = f"PROFITTO (Z={z:.2f})"
            elif pos["direzione"] == "LONG_SPREAD" and z >= -SOGLIA_USCITA:
                chiudi = True
                motivo = f"PROFITTO (Z={z:.2f})"

            if chiudi:
                pnl_a = (pa - pos["prezzo_limite_a"]) * pos["qty_a"] if pos["lato_a"] == "BUY" else (pos["prezzo_limite_a"] - pa) * pos["qty_a"]
                pnl_b = (pb - pos["prezzo_limite_b"]) * pos["qty_b"] if pos["lato_b"] == "BUY" else (pos["prezzo_limite_b"] - pb) * pos["qty_b"]
                valore_tot = pos["valore_usd"] * 2
                comm_uscita = valore_tot * comm_attuale
                pnl_netto = pnl_a + pnl_b - comm_uscita - pos.get("commissioni_pagate", 0)

                wallet["liquidita"] += (valore_tot + pnl_netto)
                wallet["volume_scambiato_usd"] += valore_tot
                wallet["storico_chiusi"].insert(0, {
                    "Coppia": f"[{pos['mercato']}] {pos['coppia']}",
                    "Direzione": pos["direzione"],
                    "Motivo": motivo,
                    "PnL Netto ($)": round(pnl_netto, 2),
                    "Rendimento %": round((pnl_netto / valore_tot) * 100, 2),
                    "Chiusura": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
                })
                msg_close = f"💰 <b>CHIUSO PAIRS</b> {pos['coppia']} [{motivo}]: <b>{pnl_netto:+.2f}$</b>"
                aggiungi_log(wallet, f"💰 CHIUSO {pos['coppia']} [{motivo}]: {pnl_netto:+.2f}$")
                invia_telegram(msg_close)
            else:
                ancora_aperte.append(pos)
        except Exception:
            ancora_aperte.append(pos)
    wallet["posizioni_aperte"] = ancora_aperte

    tutte_coppie = (
        [(a, b, "CRYPTO") for a, b in COPPIE_CRYPTO] +
        [(a, b, "FOREX") for a, b in COPPIE_FOREX] +
        [(a, b, "COMMODITY") for a, b in COPPIE_COMMODITIES]
    )

    coppie_attive = {p["coppia"] for p in wallet["posizioni_aperte"]} | {o["coppia"] for o in wallet["ordini_pendenti"]}
    cointegrate_trovate = 0

    for sym_a, sym_b, mercato in tutte_coppie:
        if (len(wallet["posizioni_aperte"]) + len(wallet["ordini_pendenti"])) >= MAX_POSIZIONI:
            break

        nome_coppia = f"{sym_a.replace('=X','').replace('=F','')} vs {sym_b.replace('=X','').replace('=F','')}"
        if nome_coppia in coppie_attive:
            continue

        if mercato == "CRYPTO":
            if sym_a not in tickers_bybit or sym_b not in tickers_bybit:
                continue
            vol_a = float(tickers_bybit[sym_a].get("quoteVolume") or 0)
            vol_b = float(tickers_bybit[sym_b].get("quoteVolume") or 0)
            if vol_a < VOLUME_MINIMO_CRYPTO or vol_b < VOLUME_MINIMO_CRYPTO:
                continue

        try:
            df_a = get_serie(sym_a, mercato)
            df_b = get_serie(sym_b, mercato)
            if df_a is None or df_b is None:
                continue

            min_len = min(len(df_a), len(df_b))
            if min_len < FINESTRA + 5:
                continue

            sa = df_a["c"].iloc[-min_len:].reset_index(drop=True)
            sb = df_b["c"].iloc[-min_len:].reset_index(drop=True)

            _, p_val, _ = coint(sa, sb)
            if pd.isna(p_val) or p_val >= 0.05:
                continue

            cointegrate_trovate += 1
            norm_a = (sa / sa.iloc[0]) * 100
            norm_b = (sb / sb.iloc[0]) * 100
            spread = norm_a - norm_b
            std_val = spread.rolling(FINESTRA).std().iloc[-1]
            if pd.isna(std_val) or std_val == 0:
                continue
            z = float((spread.iloc[-1] - spread.rolling(FINESTRA).mean().iloc[-1]) / std_val)

            pa, pb = float(sa.iloc[-1]), float(sb.iloc[-1])
            valore_gamba = (wallet["capitale_iniziale"] * ALLOCAZIONE_TRADE) / 2
            if wallet["liquidita"] < (valore_gamba * 2.05):
                break

            if z > soglia_ingresso:
                lim_a = round(pa * (1 + RANGE_LIMITE), 5)
                lim_b = round(pb * (1 - RANGE_LIMITE), 5)
                wallet["ordini_pendenti"].append({
                    "mercato": mercato,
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
                    "z_ingresso": round(z, 2),
                    "cicli_attesa": 0,
                })
                coppie_attive.add(nome_coppia)
                aggiungi_log(wallet, f"📌 ORDINE [{mercato}] {nome_coppia} (Z={z:.2f}, p={p_val:.3f})")
            elif z < -soglia_ingresso:
                lim_a = round(pa * (1 - RANGE_LIMITE), 5)
                lim_b = round(pb * (1 + RANGE_LIMITE), 5)
                wallet["ordini_pendenti"].append({
                    "mercato": mercato,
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
                    "z_ingresso": round(z, 2),
                    "cicli_attesa": 0,
                })
                coppie_attive.add(nome_coppia)
                aggiungi_log(wallet, f"📌 ORDINE [{mercato}] {nome_coppia} (Z={z:.2f}, p={p_val:.3f})")
        except Exception:
            continue

    # MODULO C: CONTROLLO RITARDI CALCIO 2-1 (1 VOLTA AL GIORNO PER CAMPIONATO)
    controlla_alert_calcio(wallet)

    livello_vip, comm_attuale, _ = get_livello_vip(wallet["volume_scambiato_usd"])
    aggiungi_log(
        wallet,
        f"Scan 80 coppie: {cointegrate_trovate} coint. | BTC Scalp: {wallet['btc_scalp_completate']}/{BTC_OBIETTIVO_OPS} | VIP: {livello_vip} ({comm_attuale*100:.3f}%)"
    )
    salva_wallet(wallet)


if __name__ == "__main__":
    esegui_ciclo()
