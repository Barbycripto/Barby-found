import base64
import json
import os
from datetime import date, datetime, timedelta
import ccxt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Barby Found — Quant & Calcio", page_icon="📈", layout="wide")

st.title("📈 Barby Found — Quant Multi-Market & Analisi Calcio")

col_top1, col_top2 = st.columns([4, 1])
with col_top2:
    if st.button("🔄 Aggiorna Live", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

WALLET_FILE = "paper_wallet.json"

CAMPIONATI_TOP5 = {
    "Italia (Serie A)": "I1",
    "Inghilterra (Premier League)": "E0",
    "Spagna (La Liga)": "SP1",
    "Germania (Bundesliga)": "D1",
    "Francia (Ligue 1)": "F1",
}

STAGIONI_5_ANNI = ["2122", "2223", "2324", "2425", "2526", "2627"]

RISULTATI_TARGET = ["2:1", "1:2", "3:1", "1:3", "1:1", "2:2", "2:3", "3:2"]

QUOTE_FISSE_DEFAULT = {
    "2:1": 9.50,
    "1:2": 11.00,
    "3:1": 15.00,
    "1:3": 19.00,
    "1:1": 7.00,
    "2:2": 14.00,
    "2:3": 26.00,
    "3:2": 24.00,
}

COPPIE_SCANNER = [
    ("EURUSD=X", "GBPUSD=X", "Azioni / Forex / Commodity (Yahoo)"),
    ("AUDUSD=X", "NZDUSD=X", "Azioni / Forex / Commodity (Yahoo)"),
    ("USDCAD=X", "USDCHF=X", "Azioni / Forex / Commodity (Yahoo)"),
    ("KO", "PEP", "Azioni / Forex / Commodity (Yahoo)"),
    ("XOM", "CVX", "Azioni / Forex / Commodity (Yahoo)"),
    ("V", "MA", "Azioni / Forex / Commodity (Yahoo)"),
    ("JPM", "BAC", "Azioni / Forex / Commodity (Yahoo)"),
    ("HD", "LOW", "Azioni / Forex / Commodity (Yahoo)"),
    ("PG", "CL", "Azioni / Forex / Commodity (Yahoo)"),
    ("CL=F", "BZ=F", "Azioni / Forex / Commodity (Yahoo)"),
    ("GC=F", "SI=F", "Azioni / Forex / Commodity (Yahoo)"),
    ("BTC-USD", "ETH-USD", "Cripto 24/7 (Yahoo)"),
    ("SOL-USD", "AVAX-USD", "Cripto 24/7 (Yahoo)"),
    ("LINK-USD", "DOT-USD", "Cripto 24/7 (Yahoo)"),
    ("ADA-USD", "XRP-USD", "Cripto 24/7 (Yahoo)"),
    ("LTC-USD", "BCH-USD", "Cripto 24/7 (Yahoo)"),
]


def carica_wallet():
    default_w = {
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
        return default_w
    try:
        with open(WALLET_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in default_w.items():
            if k not in data:
                data[k] = v
        return data
    except Exception:
        return default_w


def salva_e_attiva_su_github(nuove_coppie_list):
    token = st.secrets.get("GITHUB_TOKEN", "") if hasattr(st, "secrets") else ""
    repo = st.secrets.get("GITHUB_REPO", "Barbycripto/Barby-found") if hasattr(st, "secrets") else "Barbycripto/Barby-found"
    if not token:
        return False, "Token GitHub non configurato nei Secrets di Streamlit."

    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
    }
    url_file = f"https://github.com{repo}/contents/{WALLET_FILE}"
    try:
        r = requests.get(url_file, headers=headers, timeout=15)
        if r.status_code != 200:
            return False, f"Errore lettura wallet GitHub ({r.status_code})"
        res_json = r.json()
        sha = res_json["sha"]
        contenuto = json.loads(base64.b64decode(res_json["content"]).decode("utf-8"))

        esistenti = {(c["asset_a"], c["asset_b"]) for c in contenuto.get("coppie_custom", [])}
        aggiunte = 0
        for item in nuove_coppie_list:
            if (item["asset_a"], item["asset_b"]) not in esistenti:
                contenuto.setdefault("coppie_custom", []).append(item)
                esistenti.add((item["asset_a"], item["asset_b"]))
                aggiunte += 1

        nuovo_b64 = base64.b64encode(json.dumps(contenuto, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        put_data = {
            "message": f"Auto-attivazione {aggiunte} coppie dal Laboratorio",
            "content": nuovo_b64,
            "sha": sha,
        }
        r_put = requests.put(url_file, headers=headers, json=put_data, timeout=15)
        if r_put.status_code not in (200, 201):
            return False, f"Errore salvataggio GitHub ({r_put.status_code})"

        # Avvia subito workflow quant_bot.yml
        url_wf = f"https://github.com{repo}/actions/workflows/quant_bot.yml/dispatches"
        requests.post(url_wf, headers=headers, json={"ref": "main"}, timeout=10)
        return True, f"Attivate {aggiunte} coppie su GitHub e avviato subito il Bot!"
    except Exception as e:
        return False, f"Eccezione GitHub: {str(e)}"


def esegui_backtest_coppia(sa, sb, periodo="1y", finestra=30, z_in=1.5, z_out=0.2, fee_pct=0.10):
    try:
        dfa = yf.download(sa, period=periodo, interval="1d", progress=False)
        dfb = yf.download(sb, period=periodo, interval="1d", progress=False)
        if dfa is None or dfb is None or dfa.empty or dfb.empty:
            return None
        ca = dfa["Close"].iloc[:, 0] if isinstance(dfa["Close"], pd.DataFrame) else dfa["Close"]
        cb = dfb["Close"].iloc[:, 0] if isinstance(dfb["Close"], pd.DataFrame) else dfb["Close"]
        df = pd.DataFrame({"a": ca, "b": cb}).dropna()
        if len(df) < finestra + 20:
            return None

        _, pval, _ = coint(df["a"].values, df["b"].values)
        model = sm.OLS(df["a"].values, sm.add_constant(df["b"].values)).fit()
        hedge = float(model.params[1])
        df["spread"] = df["a"] - hedge * df["b"]
        df["mean"] = df["spread"].rolling(finestra).mean()
        df["std"] = df["spread"].rolling(finestra).std().replace(0, np.nan)
        df["z"] = (df["spread"] - df["mean"]) / df["std"]
        df = df.dropna().copy()

        capitale = 1000.0
        equity = []
        pos = 0
        z_entry = 0.0
        wins = 0
        trades = 0
        long_pts = []
        short_pts = []
        fee = fee_pct / 100.0

        for idx, row in df.iterrows():
            z = float(row["z"])
            if pos == 0:
                if z <= -z_in:
                    pos = 1
                    z_entry = z
                    capitale -= capitale * fee
                    long_pts.append((idx, z))
                elif z >= z_in:
                    pos = -1
                    z_entry = z
                    capitale -= capitale * fee
                    short_pts.append((idx, z))
            elif pos == 1 and z >= -z_out:
                pnl = capitale * 0.02 * max(abs(z_entry) - abs(z), 0.1) - (capitale * fee)
                capitale += pnl
                if pnl > 0:
                    wins += 1
                trades += 1
                pos = 0
            elif pos == -1 and z <= z_out:
                pnl = capitale * 0.02 * max(abs(z_entry) - abs(z), 0.1) - (capitale * fee)
                capitale += pnl
                if pnl > 0:
                    wins += 1
                trades += 1
                pos = 0
            equity.append(capitale)

        df["equity"] = equity
        rend_netto = ((capitale - 1000.0) / 1000.0) * 100.0
        win_rate = (wins / trades * 100.0) if trades > 0 else 0.0
        roll_max = df["equity"].cummax()
        dd = ((df["equity"] - roll_max) / roll_max * 100.0).min()
        rets = df["equity"].pct_change().dropna()
        sharpe = float((rets.mean() / rets.std()) * np.sqrt(252)) if len(rets) > 2 and rets.std() > 0 else 0.0

        return {
            "df": df,
            "rend_netto": rend_netto,
            "win_rate": win_rate,
            "trades": trades,
            "max_dd": float(dd),
            "sharpe": sharpe,
            "pval": float(pval),
            "long_pts": long_pts,
            "short_pts": short_pts,
        }
    except Exception:
        return None


tab1, tab2, tab3 = st.tabs(
    [
        "📡 Portafoglio Bot Live",
        "🧪 Laboratorio & Backtest",
        "⚽ Analisi Storica Calcio (2021–2026)",
    ]
)

# ==============================================================================
# TAB 1: PORTAFOGLIO BOT LIVE
# ==============================================================================
with tab1:
    wallet = carica_wallet()
    val_btc = sum(l.get("costo_usd", 0) for l in wallet.get("btc_lotti", []))
    val_coppie = sum(p.get("allocazione", 0) for p in wallet.get("posizioni_aperte", []))
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    vault = float(wallet.get("profit_vault", 0.0))
    patrimonio_tot = cap_disp + vault + val_btc + val_coppie

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("💰 Patrimonio Complessivo", f"${patrimonio_tot:,.2f}")
    c2.metric("🏦 Cassaforte Profitti (Isolati)", f"${vault:,.2f}", "100% Utili Protetti")
    c3.metric("💼 Capitale Operativo Libero", f"${cap_disp:,.2f}", f"In uso: ${val_btc + val_coppie:,.2f}")
    c4.metric("🧾 Commissioni / Volume", f"${wallet.get('commissioni_totali', 0):,.2f}", f"Vol: ${wallet.get('volume_totale', 0):,.0f}")

    st.divider()
    st.subheader("₿ Strategia Continua BTC (+1.000 Vendita & Riacquisto)")
    lotti = wallet.get("btc_lotti", [])
    if lotti:
        df_lotti = pd.DataFrame(lotti)
        st.dataframe(df_lotti, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC attivo al momento — verrà aperto al prossimo ciclo.")

    st.divider()
    col_g1, col_g2 = st.columns(2)

    with col_g1:
        st.subheader("📊 Grafico Spread Live 15m (BTC/USD vs ETH/USD)")
        try:
            ex_k = ccxt.kraken({"enableRateLimit": True})
