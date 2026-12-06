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

CAMPIONATI_TOP3 = {
    "Italia (Serie A)": "I1",
    "Spagna (La Liga)": "SP1",
    "Inghilterra (Premier League)": "E0",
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

PROSSIME_PARTITE_CALENDARIO = [
    {"Data": "06/12/2026 16:15", "Campionato": "Spagna (La Liga)", "Casa": "Athletic Bilbao", "Trasferta": "Real Madrid"},
    {"Data": "06/12/2026 17:30", "Campionato": "Inghilterra (Premier League)", "Casa": "Tottenham", "Trasferta": "Arsenal"},
    {"Data": "06/12/2026 18:00", "Campionato": "Italia (Serie A)", "Casa": "Juventus", "Trasferta": "Udinese"},
    {"Data": "06/12/2026 18:30", "Campionato": "Spagna (La Liga)", "Casa": "Getafe", "Trasferta": "Valencia"},
    {"Data": "06/12/2026 20:45", "Campionato": "Italia (Serie A)", "Casa": "Milan", "Trasferta": "Parma"},
    {"Data": "06/12/2026 21:00", "Campionato": "Spagna (La Liga)", "Casa": "Atletico Madrid", "Trasferta": "Betis"},
    {"Data": "07/12/2026 18:30", "Campionato": "Italia (Serie A)", "Casa": "Venezia", "Trasferta": "Sassuolo"},
    {"Data": "07/12/2026 20:45", "Campionato": "Italia (Serie A)", "Casa": "Fiorentina", "Trasferta": "Cagliari"},
    {"Data": "07/12/2026 21:00", "Campionato": "Spagna (La Liga)", "Casa": "Sevilla", "Trasferta": "Malaga"},
    {"Data": "11/12/2026 20:45", "Campionato": "Italia (Serie A)", "Casa": "Udinese", "Trasferta": "Frosinone"},
    {"Data": "11/12/2026 21:00", "Campionato": "Spagna (La Liga)", "Casa": "Elche", "Trasferta": "Sevilla"},
    {"Data": "12/12/2026 14:00", "Campionato": "Spagna (La Liga)", "Casa": "Levante", "Trasferta": "Alaves"},
    {"Data": "12/12/2026 15:00", "Campionato": "Italia (Serie A)", "Casa": "Cagliari", "Trasferta": "Venezia"},
    {"Data": "12/12/2026 16:00", "Campionato": "Inghilterra (Premier League)", "Casa": "Fulham", "Trasferta": "Brentford"},
    {"Data": "12/12/2026 16:00", "Campionato": "Inghilterra (Premier League)", "Casa": "Ipswich", "Trasferta": "Newcastle"},
    {"Data": "12/12/2026 16:00", "Campionato": "Inghilterra (Premier League)", "Casa": "Liverpool", "Trasferta": "Leeds"},
    {"Data": "12/12/2026 16:15", "Campionato": "Spagna (La Liga)", "Casa": "Villarreal", "Trasferta": "Vallecano"},
    {"Data": "12/12/2026 18:00", "Campionato": "Italia (Serie A)", "Casa": "Lecce", "Trasferta": "Sassuolo"},
    {"Data": "12/12/2026 18:30", "Campionato": "Inghilterra (Premier League)", "Casa": "Man City", "Trasferta": "Chelsea"},
    {"Data": "12/12/2026 18:30", "Campionato": "Spagna (La Liga)", "Casa": "Malaga", "Trasferta": "Barcelona"},
    {"Data": "12/12/2026 20:45", "Campionato": "Italia (Serie A)", "Casa": "Como", "Trasferta": "Bologna"},
    {"Data": "12/12/2026 21:00", "Campionato": "Spagna (La Liga)", "Casa": "Betis", "Trasferta": "Racing Santander"},
    {"Data": "13/12/2026 12:30", "Campionato": "Italia (Serie A)", "Casa": "Lazio", "Trasferta": "Roma"},
    {"Data": "13/12/2026 14:00", "Campionato": "Spagna (La Liga)", "Casa": "Atletico Madrid", "Trasferta": "Valencia"},
    {"Data": "13/12/2026 15:00", "Campionato": "Italia (Serie A)", "Casa": "Inter", "Trasferta": "Torino"},
    {"Data": "13/12/2026 15:00", "Campionato": "Inghilterra (Premier League)", "Casa": "Brighton", "Trasferta": "Everton"},
    {"Data": "13/12/2026 15:00", "Campionato": "Inghilterra (Premier League)", "Casa": "Sunderland", "Trasferta": "Nott'm Forest"},
    {"Data": "13/12/2026 15:00", "Campionato": "Inghilterra (Premier League)", "Casa": "Arsenal", "Trasferta": "Bournemouth"},
    {"Data": "13/12/2026 16:15", "Campionato": "Spagna (La Liga)", "Casa": "La Coruna", "Trasferta": "Athletic Bilbao"},
    {"Data": "13/12/2026 17:30", "Campionato": "Inghilterra (Premier League)", "Casa": "Coventry", "Trasferta": "Aston Villa"},
    {"Data": "13/12/2026 18:00", "Campionato": "Italia (Serie A)", "Casa": "Parma", "Trasferta": "Fiorentina"},
    {"Data": "13/12/2026 18:30", "Campionato": "Spagna (La Liga)", "Casa": "Sociedad", "Trasferta": "Getafe"},
    {"Data": "13/12/2026 20:00", "Campionato": "Inghilterra (Premier League)", "Casa": "Crystal Palace", "Trasferta": "Man United"},
    {"Data": "13/12/2026 20:45", "Campionato": "Italia (Serie A)", "Casa": "Napoli", "Trasferta": "Milan"},
    {"Data": "13/12/2026 21:00", "Campionato": "Spagna (La Liga)", "Casa": "Real Madrid", "Trasferta": "Osasuna"},
    {"Data": "14/12/2026 18:30", "Campionato": "Italia (Serie A)", "Casa": "Atalanta", "Trasferta": "Genoa"},
    {"Data": "14/12/2026 20:45", "Campionato": "Italia (Serie A)", "Casa": "Juventus", "Trasferta": "Monza"},
    {"Data": "14/12/2026 21:00", "Campionato": "Inghilterra (Premier League)", "Casa": "Hull", "Trasferta": "Tottenham"},
    {"Data": "14/12/2026 21:00", "Campionato": "Spagna (La Liga)", "Casa": "Espanol", "Trasferta": "Celta"},
]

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
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
    url_file = f"https://api.github.com/repos/{repo}/contents/{WALLET_FILE}"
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
        r_put = requests.put(
            url_file,
            headers=headers,
            json={"message": f"Auto-attivazione {aggiunte} coppie", "content": nuovo_b64, "sha": sha},
            timeout=15,
        )
        if r_put.status_code not in (200, 201):
            return False, f"Errore salvataggio GitHub ({r_put.status_code})"
        url_wf = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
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
        equity, pos, z_entry, wins, trades = [], 0, 0.0, 0, 0
        long_pts, short_pts = [], []
        fee = fee_pct / 100.0
        for idx, row in df.iterrows():
            z = float(row["z"])
            if pos == 0:
                if z <= -z_in:
                    pos, z_entry = 1, z
                    capitale -= capitale * fee
                    long_pts.append((idx, z))
                elif z >= z_in:
                    pos, z_entry = -1, z
                    capitale -= capitale * fee
                    short_pts.append((idx, z))
            elif pos == 1 and z >= -z_out:
                pnl = capitale * 0.02 * max(abs(z_entry) - abs(z), 0.1) - (capitale * fee)
                capitale += pnl
                wins += int(pnl > 0)
                trades += 1
                pos = 0
            elif pos == -1 and z <= z_out:
                pnl = capitale * 0.02 * max(abs(z_entry) - abs(z), 0.1) - (capitale * fee)
                capitale += pnl
                wins += int(pnl > 0)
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
        st.dataframe(pd.DataFrame(lotti), use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC attivo al momento — verrà aperto al prossimo ciclo.")

    st.divider()
    col_g1, col_g2 = st.columns(2)
    with col_g1:
        st.subheader("📊 Grafico Spread Live 15m (BTC/USD vs ETH/USD)")
        try:
            ex_k = ccxt.kraken({"enableRateLimit": True})
            ra = ex_k.fetch_ohlcv("BTC/USD", timeframe="15m", limit=60)
            rb = ex_k.fetch_ohlcv("ETH/USD", timeframe="15m", limit=60)
            dfa = pd.DataFrame(ra, columns=["ts", "o", "h", "l", "c", "v"])
            dfb = pd.DataFrame(rb, columns=["ts", "o", "h", "l", "c", "v"])
            dfa["time"] = pd.to_datetime(dfa["ts"], unit="ms")
            ratio = (dfa["c"] / dfb["c"]).values
            fig_c = go.Figure(
                data=[
                    go.Candlestick(
                        x=dfa["time"],
                        open=ratio * 0.999,
                        high=ratio * 1.001,
                        low=ratio * 0.9985,
                        close=ratio,
                        name="Ratio BTC/ETH",
                    )
                ]
            )
            fig_c.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=20), xaxis_rangeslider_visible=False)
            st.plotly_chart(fig_c, use_container_width=True)
        except Exception as e:
            st.warning(f"Feed candele temporaneamente non disponibile: {e}")

    with col_g2:
        st.subheader("📡 Radar Live Z-Score (Top Coppie Monitorate)")
        try:
            ex_r = ccxt.kraken({"enableRateLimit": True})
            coppie_radar = [
                ("SOL/USD", "NEAR/USD", "SOL/NEAR"),
                ("AVAX/USD", "DOT/USD", "AVAX/DOT"),
                ("LINK/USD", "DOT/USD", "LINK/DOT"),
                ("ADA/USD", "XRP/USD", "ADA/XRP"),
                ("LINK/USD", "UNI/USD", "LINK/UNI"),
                ("ETH/USD", "SOL/USD", "ETH/SOL"),
                ("BTC/USD", "ETH/USD", "BTC/ETH"),
                ("SOL/USD", "AVAX/USD", "SOL/AVAX"),
            ]
            labels_r, z_vals_r, colors_r = [], [], []
            for sa, sb, lbl in coppie_radar:
                oa = ex_r.fetch_ohlcv(sa, timeframe="15m", limit=50)
                ob = ex_r.fetch_ohlcv(sb, timeframe="15m", limit=50)
                s1 = pd.Series([x[4] for x in oa])
                s2 = pd.Series([x[4] for x in ob])
                sp = s1 - (s1.mean() / s2.mean()) * s2
                zv = float(((sp - sp.rolling(25).mean()) / sp.rolling(25).std()).iloc[-1])
                labels_r.append(lbl)
                z_vals_r.append(round(zv, 2))
                colors_r.append("#FF4B4B" if zv >= 1.25 else ("#00CC96" if zv <= -1.25 else "#636EFA"))
            fig_r = go.Figure(
                go.Bar(
                    x=z_vals_r,
                    y=labels_r,
                    orientation="h",
                    marker_color=colors_r,
                    text=[f"{v:+.2f}" for v in z_vals_r],
                    textposition="outside",
                )
            )
            fig_r.add_vline(x=-1.25, line_dash="dash", line_color="#00CC96")
            fig_r.add_vline(x=1.25, line_dash="dash", line_color="#FF4B4B")
            fig_r.update_layout(height=320, margin=dict(l=10, r=30, t=20, b=20), xaxis=dict(range=[-3.5, 3.5]))
            st.plotly_chart(fig_r, use_container_width=True)
        except Exception as e:
            st.warning(f"Radar live in aggiornamento: {e}")

    st.divider()
    st.subheader("🟢 Posizioni Aperte (Pairs Trading)")
    aperte = wallet.get("posizioni_aperte", [])
    if aperte:
        st.dataframe(pd.DataFrame(aperte), use_container_width=True, hide_index=True)
    else:
        st.info("Nessuna posizione pairs trading aperta al momento.")

    st.subheader("📘 Storico Ultime Operazioni Chiuse")
    chiusi = wallet.get("storico_chiusi", [])
    if chiusi:
        st.dataframe(pd.DataFrame(chiusi), use_container_width=True, hide_index=True)
    else:
        st.caption("Le chiusure in profitto versate nella Cassaforte appariranno qui.")

    st.subheader("📜 Ultimi Log del Bot")
    for riga in [r for r in wallet.get("log", []) if "bybit" not in r.lower()]:
        st.text(riga)


# ==============================================================================
# TAB 2: LABORATORIO & BACKTEST
# ==============================================================================
with tab2:
    st.subheader("🧪 Laboratorio & Backtest Pairs Trading (con Auto-Attivazione)")

    if st.button("🚀 Trova e Attiva Subito le Migliori Coppie", type="primary"):
        with st.spinner("Scansione automatica di 16 coppie multi-mercato in corso..."):
            trovate = []
            for sa, sb, mkt_lbl in COPPIE_SCANNER:
                res = esegui_backtest_coppia(sa, sb, periodo="1y", finestra=30, z_in=1.25, z_out=0.20, fee_pct=0.10)
                if res and res["rend_netto"] > 0 and res["win_rate"] >= 60.0 and res["pval"] < 0.15:
                    mkt_code = "crypto" if "Cripto" in mkt_lbl else "yahoo"
                    trovate.append(
                        {
                            "asset_a": sa.replace("-USD", "/USDT") if mkt_code == "crypto" else sa,
                            "asset_b": sb.replace("-USD", "/USDT") if mkt_code == "crypto" else sb,
                            "mercato": mkt_code,
                            "soglia": 1.25,
                            "rend_bt": round(res["rend_netto"], 2),
                            "win_rate": round(res["win_rate"], 1),
                        }
                    )
            if trovate:
                st.success(f"Individuate {len(trovate)} coppie profittevoli (Win Rate >= 60%):")
                st.dataframe(pd.DataFrame(trovate), use_container_width=True, hide_index=True)
                ok_gh, msg_gh = salva_e_attiva_su_github(trovate)
                if ok_gh:
                    st.success(f"✅ {msg_gh}")
                else:
                    st.warning(f"⚠️ {msg_gh}")
            else:
                st.info("Nessuna coppia ha superato tutti i filtri stretti in questo istante.")

    st.divider()
    c_m1, c_m2, c_m3 = st.columns(3)
    mercato_bt = c_m1.selectbox("Mercato", ["Azioni / Forex / Commodity (Yahoo)", "Cripto 24/7 (Yahoo)"])
    default_a = "EURUSD=X" if "Azioni" in mercato_bt else "BTC-USD"
    default_b = "GBPUSD=X" if "Azioni" in mercato_bt else "ETH-USD"
    sym_a = c_m2.text_input("Ticker Asset A", value=default_a)
    sym_b = c_m3.text_input("Ticker Asset B", value=default_b)

    c_p1, c_p2, c_p3, c_p4 = st.columns(4)
    periodo_bt = c_p1.selectbox("Periodo Storico", ["6mo", "1y", "2y"], index=1)
    finestra_bt = c_p2.number_input("Finestra Mobile", min_value=10, max_value=100, value=30)
    z_in_bt = c_p3.number_input("Soglia Ingresso Z-Score", min_value=0.5, max_value=4.0, value=1.50, step=0.25)
    z_out_bt = c_p4.number_input("Soglia Uscita Z-Score", min_value=0.0, max_value=1.5, value=0.20, step=0.05)
    fee_bt = st.slider("Commissione per Operazione (%)", min_value=0.0, max_value=0.50, value=0.10, step=0.05)

    if st.button("🚀 Avvia Backtest"):
        with st.spinner("Calcolo cointegrazione e simulazione storica..."):
            res_bt = esegui_backtest_coppia(sym_a, sym_b, periodo_bt, int(finestra_bt), float(z_in_bt), float(z_out_bt), float(fee_bt))
            if res_bt is None:
                st.error("Dati insufficienti per i ticker inseriti.")
            else:
                k1, k2, k3, k4, k5 = st.columns(5)
                k1.metric("Rendimento Netto", f"{res_bt['rend_netto']:+.2f}%")
                k2.metric("Win Rate", f"{res_bt['win_rate']:.1f}%", f"{res_bt['trades']} cicli")
                k3.metric("Max Drawdown", f"{res_bt['max_dd']:.2f}%")
                k4.metric("Sharpe Ratio", f"{res_bt['sharpe']:.2f}")
                coint_lbl = "Coint. OK" if res_bt["pval"] < 0.05 else "Non Coint."
                k5.metric("Cointegrazione (p-val)", f"{res_bt['pval']:.4f}", coint_lbl)

                if res_bt["rend_netto"] > 0 and res_bt["win_rate"] >= 60.0 and res_bt["pval"] < 0.05:
                    mkt_code = "crypto" if "Cripto" in mercato_bt else "yahoo"
                    nuova_c = [
                        {
                            "asset_a": sym_a.replace("-USD", "/USDT") if mkt_code == "crypto" else sym_a,
                            "asset_b": sym_b.replace("-USD", "/USDT") if mkt_code == "crypto" else sym_b,
                            "mercato": mkt_code,
                            "soglia": float(z_in_bt),
                        }
                    ]
                    ok_g, msg_g = salva_e_attiva_su_github(nuova_c)
                    if ok_g:
                        st.success(f"🤖 Segnale Positivo Rilevato! {msg_g}")
                    else:
                        st.info(f"🤖 Segnale Positivo! ({msg_g})")

                cg1, cg2 = st.columns(2)
                with cg1:
                    st.markdown("**Curva dei Profitti ($)**")
                    fig_eq = go.Figure(
                        go.Scatter(
                            x=res_bt["df"].index,
                            y=res_bt["df"]["equity"],
                            mode="lines",
                            line=dict(color="#00CC96", width=2.5),
                            fill="tozeroy",
                            fillcolor="rgba(0, 204, 150, 0.12)",
                        )
                    )
                    fig_eq.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=20))
                    st.plotly_chart(fig_eq, use_container_width=True)

                with cg2:
                    st.markdown("**Andamento Z-Score e Segnali**")
                    fig_z = go.Figure()
                    fig_z.add_trace(go.Scatter(x=res_bt["df"].index, y=res_bt["df"]["z"], mode="lines", name="Z-Score"))
                    fig_z.add_hline(y=z_in_bt, line_dash="dash", line_color="#FF4B4B")
                    fig_z.add_hline(y=-z_in_bt, line_dash="dash", line_color="#00CC96")
                    if res_bt["long_pts"]:
                        fig_z.add_trace(
                            go.Scatter(
                                x=[p[0] for p in res_bt["long_pts"]],
                                y=[p[1] for p in res_bt["long_pts"]],
                                mode="markers",
                                marker=dict(symbol="triangle-up", size=10, color="#00CC96"),
                                name="Long",
                            )
                        )
                    if res_bt["short_pts"]:
                        fig_z.add_trace(
                            go.Scatter(
                                x=[p[0] for p in res_bt["short_pts"]],
                                y=[p[1] for p in res_bt["short_pts"]],
                                mode="markers",
                                marker=dict(symbol="triangle-down", size=10, color="#FF4B4B"),
                                name="Short",
                            )
                        )
                    fig_z.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=20))
                    st.plotly_chart(fig_z, use_container_width=True)


# ==============================================================================
# TAB 3: ANALISI STORICA CALCIO TOP 3 CAMPIONATI (2021-2026) + TOP 3 + CALENDARIO
# ==============================================================================
@st.cache_data(ttl=3600)
def carica_dati_top3_campionati():
    righe = []
    for nome_camp, cod_lega in CAMPIONATI_TOP3.items():
        for stag in STAGIONI_5_ANNI:
            url = f"https://www.football-data.co.uk/mmz4281/{stag}/{cod_lega}.csv"
            try:
                df = pd.read_csv(url, on_bad_lines="skip")
                if not {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(df.columns):
                    continue
                df = df.dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]).copy()
                df["DataObj"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
                df = df.dropna(subset=["DataObj"])
                df["FTHG"] = df["FTHG"].astype(int)
                df["FTAG"] = df["FTAG"].astype(int)

                for _, row in df.iterrows():
                    hg, ag = row["FTHG"], row["FTAG"]
                    ris_casa = f"{hg}:{ag}"
                    ris_trasf = f"{ag}:{hg}"
                    avg_h = float(row["AvgH"]) if "AvgH" in df.columns and pd.notna(row["AvgH"]) else (
                        float(row["B365H"]) if "B365H" in df.columns and pd.notna(row["B365H"]) else 2.20
                    )
                    avg_d = float(row["AvgD"]) if "AvgD" in df.columns and pd.notna(row["AvgD"]) else (
                        float(row["B365D"]) if "B365D" in df.columns and pd.notna(row["B365D"]) else 3.40
                    )
                    avg_a = float(row["AvgA"]) if "AvgA" in df.columns and pd.notna(row["AvgA"]) else (
                        float(row["B365A"]) if "B365A" in df.columns and pd.notna(row["B365A"]) else 3.20
                    )

                    righe.append(
                        {
                            "Campionato": nome_camp,
                            "Squadra": str(row["HomeTeam"]).strip(),
                            "Avversario": str(row["AwayTeam"]).strip(),
                            "Dove": "Casa",
                            "Data": row["DataObj"],
                            "Anno": int(row["DataObj"].year),
                            "RisultatoSquadra": ris_casa,
                            "ScoreReale": f"{hg}:{ag}",
                            "QuotaH": avg_h,
                            "QuotaD": avg_d,
                            "QuotaA": avg_a,
                        }
                    )
                    righe.append(
                        {
                            "Campionato": nome_camp,
                            "Squadra": str(row["AwayTeam"]).strip(),
                            "Avversario": str(row["HomeTeam"]).strip(),
                            "Dove": "Trasferta",
                            "Data": row["DataObj"],
                            "Anno": int(row["DataObj"].year),
                            "RisultatoSquadra": ris_trasf,
                            "ScoreReale": f"{hg}:{ag}",
                            "QuotaH": avg_h,
                            "QuotaD": avg_d,
                            "QuotaA": avg_a,
                        }
                    )
            except Exception:
                continue
    if not righe:
        return pd.DataFrame()
    return pd.DataFrame(righe).sort_values("Data").reset_index(drop=True)


def calcola_quota_risultato_esatto(row, ris_target):
    base = QUOTE_FISSE_DEFAULT.get(ris_target, 10.0)
    g1, g2 = map(int, ris_target.split(":"))
    if g1 > g2:
        fattore = max(0.65, min(1.85, row["QuotaH"] / 2.10)) if row["Dove"] == "Casa" else max(0.65, min(1.85, row["QuotaA"] / 2.60))
    elif g1 == g2:
        fattore = max(0.75, min(1.50, row["QuotaD"] / 3.40))
    else:
        fattore = max(0.65, min(1.85, row["QuotaA"] / 2.80)) if row["Dove"] == "Casa" else max(0.65, min(1.85, row["QuotaH"] / 2.20))
    return round(base * fattore, 2)


def analizza_statistiche_squadre(df_base, squadre_list, risultati_list):
    righe_rit = []
    for sq in squadre_list:
        sub_sq = df_base[df_base["Squadra"] == sq].sort_values("Data").reset_index(drop=True)
        if len(sub_sq) < 5:
            continue
        n_part = len(sub_sq)
        hit_mask = sub_sq["RisultatoSquadra"].isin(risultati_list).values
        n_hit = int(hit_mask.sum())
        freq_pct = (n_hit / n_part) * 100.0

        ritardi_storici = []
        cont = 0
        ultima_data_str = "Mai nel periodo"
        for idx_m, is_hit in enumerate(hit_mask):
            if is_hit:
                ritardi_storici.append(cont)
                cont = 0
                ultima_data_str = sub_sq.loc[idx_m, "Data"].strftime("%d/%m/%y")
            else:
                cont += 1
        ritardo_attuale = cont
        ritardo_max = max(ritardi_storici + [ritardo_attuale]) if (ritardi_storici or ritardo_attuale > 0) else 0
        ritardo_medio = round(float(np.mean(ritardi_storici)), 1) if ritardi_storici else float(ritardo_attuale)
        pressione = round(ritardo_attuale / ritardo_medio, 2) if ritardo_medio > 0 else 0.0

        quote_match = []
        for _, rm in sub_sq.iterrows():
            qs = [calcola_quota_risultato_esatto(rm, r_t) for r_t in risultati_list]
            q_comb = 1.0 / sum(1.0 / q for q in qs)
            quote_match.append(q_comb)
        q_media_bk = float(np.mean(quote_match))
        prob_implicita = (1.0 / q_media_bk) * 100.0 if q_media_bk > 0 else 0.0

        righe_rit.append(
            {
                "Squadra": sq,
                "Campionato": sub_sq["Campionato"].iloc[0],
                "Partite": n_part,
                "Uscite": n_hit,
                "Freq. Storica %": round(freq_pct, 1),
                "Prob. Implicita BK %": round(prob_implicita, 1),
                "Scostamento %": round(freq_pct - prob_implicita, 1),
                "Quota Media BK": round(q_media_bk, 2),
                "Ritardo Attuale": ritardo_attuale,
                "Ritardo Medio": ritardo_medio,
                "Ritardo Max 5Y": ritardo_max,
                "Indice Pressione": pressione,
                "Ultima Uscita": ultima_data_str,
            }
        )
    if not righe_rit:
        return pd.DataFrame()
    return pd.DataFrame(righe_rit)


with tab3:
    st.subheader("⚽ Storico 3 Campionati (Italia, Spagna, Inghilterra 2021–2026) & Probabilità Top 3")
    df_calcio = carica_dati_top3_campionati()

    if df_calcio.empty:
        st.warning("Impossibile scaricare i dati storici al momento. Riprova tra qualche secondo.")
    else:
        f1, f2, f3 = st.columns([1.2, 1, 1.8])
        camp_scelti = f1.multiselect(
            "Campionati (Top 3)",
            options=list(CAMPIONATI_TOP3.keys()),
            default=list(CAMPIONATI_TOP3.keys()),
        )
        luogo_scelto = f2.selectbox(
            "Luogo Partite",
            ["Tutte (Casa + Trasferta)", "Solo in Casa", "Solo in Trasferta"],
        )

        df_camp = df_calcio[df_calcio["Campionato"].isin(camp_scelti)].copy()
        if luogo_scelto == "Solo in Casa":
            df_camp = df_camp[df_camp["Dove"] == "Casa"]
        elif luogo_scelto == "Solo in Trasferta":
            df_camp = df_camp[df_camp["Dove"] == "Trasferta"]

        tutte_squadre = sorted(df_camp["Squadra"].unique().tolist())

        st.markdown("**📅 Filtro Calendario (gg/mm/aa)**")
        c_cal1, c_cal2, c_cal3 = st.columns(3)
        preset_data = c_cal1.selectbox(
            "Intervallo Rapido",
            [
                "Tutto lo storico (2021–2026)",
                "Solo Anno 2026",
                "Solo Anno 2025",
                "Ultimi 12 Mesi",
                "Personalizzato da Calendario",
            ],
        )
        min_d = df_calcio["Data"].min().date()
        max_d = df_calcio["Data"].max().date()

        if preset_data == "Solo Anno 2026":
            d_ini, d_fine = date(2026, 1, 1), max_d
        elif preset_data == "Solo Anno 2025":
            d_ini, d_fine = date(2025, 1, 1), date(2025, 12, 31)
        elif preset_data == "Ultimi 12 Mesi":
            d_ini, d_fine = max_d - timedelta(days=365), max_d
        else:
            d_ini, d_fine = min_d, max_d

        data_dal = c_cal2.date_input("Dal (gg/mm/aa)", value=d_ini, min_value=min_d, max_value=max_d, format="DD/MM/YYYY")
        data_al = c_cal3.date_input("Al (gg/mm/aa)", value=d_fine, min_value=min_d, max_value=max_d, format="DD/MM/YYYY")

        st.markdown("**🎯 Seleziona Risultati Esatti (Flag)**")
        cols_flag = st.columns(8)
        risultati_attivi = []
        for idx_r, ris in enumerate(RISULTATI_TARGET):
            if cols_flag[idx_r].checkbox(ris, value=(ris in ["2:1", "1:2", "1:1"])):
                risultati_attivi.append(ris)

        df_periodo = df_camp[
            (df_camp["Data"].dt.date >= data_dal)
            & (df_camp["Data"].dt.date <= data_al)
        ].copy()

        # ----------------------------------------------------------------------
        # RADAR TOP 3 SQUADRE & PROBABILITÀ COMBINATA SU 3 SQUADRE
        # ----------------------------------------------------------------------
        top3_names = []
        if risultati_attivi and not df_periodo.empty:
            st.divider()
            st.subheader(f"🏆 Radar Top 3 Squadre & Probabilità Combinata ({luogo_scelto})")
            df_all_stats = analizza_statistiche_squadre(df_periodo, tutte_squadre, risultati_attivi)
            if not df_all_stats.empty:
                df_top3 = df_all_stats.sort_values(
                    by=["Indice Pressione", "Ritardo Attuale", "Freq. Storica %"],
                    ascending=[False, False, False],
                ).head(3)
                top3_names = df_top3["Squadra"].tolist()

                probs_singole = [min(0.95, max(0.01, p / 100.0)) for p in df_top3["Freq. Storica %"].tolist()]
                prob_almeno_una = (1.0 - np.prod([1.0 - p for p in probs_singole])) * 100.0
                prob_bk_singole = [min(0.95, max(0.01, p / 100.0)) for p in df_top3["Prob. Implicita BK %"].tolist()]
                prob_bk_almeno_una = (1.0 - np.prod([1.0 - p for p in prob_bk_singole])) * 100.0

                pt1, pt2, pt3 = st.columns(3)
                pt1.metric(
                    "🎯 Probabilità Combinata Top 3 Squadre",
                    f"{prob_almeno_una:.1f}%",
                    f"Implicita Bookmaker: {prob_bk_almeno_una:.1f}%",
                )
                pt2.metric(
                    "🥇 Top 3 Squadre Individuate",
                    " | ".join(top3_names),
                    f"Risultati: {', '.join(risultati_attivi)}",
                )
                pt3.metric(
                    "🔥 Ritardo / Pressione Media Top 3",
                    f"{df_top3['Ritardo Attuale'].mean():.1f} turni",
                    f"Pressione: {df_top3['Indice Pressione'].mean():.2f}x",
                )
                st.dataframe(df_top3, use_container_width=True, hide_index=True)

        # ----------------------------------------------------------------------
        # PROSSIME PARTITE IN CALENDARIO (SERIE A, LA LIGA, PREMIER LEAGUE)
        # ----------------------------------------------------------------------
        st.divider()
        st.subheader("🗓️ Prossime Partite in Calendario (Dicembre 2026 — Top 3 Campionati)")
        df_cal_next = pd.DataFrame(PROSSIME_PARTITE_CALENDARIO)
        df_cal_next = df_cal_next[df_cal_next["Campionato"].isin(camp_scelti)].copy()
        solo_top3_cal = st.checkbox("Evidenzia / Filtra solo partite delle Top 3 Squadre in ritardo", value=False)
        if not df_cal_next.empty:
            def segna_top3(row):
                match_t3 = []
                if row["Casa"] in top3_names:
                    match_t3.append(f"🔥 {row['Casa']} (Casa)")
                if row["Trasferta"] in top3_names:
                    match_t3.append(f"🔥 {row['Trasferta']} (Trasferta)")
                return " | ".join(match_t3) if match_t3 else "-"

            df_cal_next["Focus Top 3"] = df_cal_next.apply(segna_top3, axis=1)
            if solo_top3_cal and top3_names:
                df_cal_next = df_cal_next[df_cal_next["Focus Top 3"] != "-"]
            st.dataframe(df_cal_next, use_container_width=True, hide_index=True)

        # Selezione squadre per dettaglio e Fibonacci
        auto_top3 = f3.checkbox("Usa automaticamente le Top 3 Squadre in ritardo", value=True)
        tutte_flag = f3.checkbox("Seleziona TUTTE le squadre dei 3 campionati", value=False)

        if auto_top3 and top3_names:
            squadre_scelte = top3_names
            f3.caption(f"Top 3 attive ({luogo_scelto}): {', '.join(squadre_scelte)}")
        elif tutte_flag:
            squadre_scelte = tutte_squadre
            f3.caption(f"Selezionate tutte le {len(squadre_scelte)} squadre.")
        else:
            default_sq = [s for s in ["Inter", "Juventus", "Milan", "Man City", "Arsenal", "Real Madrid", "Barcelona"] if s in tutte_squadre]
            squadre_scelte = f3.multiselect("Squadre da analizzare", options=tutte_squadre, default=default_sq[:3])

        if not squadre_scelte or not risultati_attivi:
            st.info("Seleziona almeno una squadra e un risultato esatto per avviare analisi e simulazione.")
        else:
            st.divider()
            st.subheader(f"⏱️ Dettaglio Ritardi (2021–2026) & Quote Bookmaker ({luogo_scelto})")
            df_rit = analizza_statistiche_squadre(df_periodo, squadre_scelte, risultati_attivi)

            if not df_rit.empty:
                df_rit = df_rit.sort_values("Ritardo Attuale", ascending=False)
                st.dataframe(df_rit, use_container_width=True, hide_index=True)

                st.markdown("**📆 Distribuzione Risultati Esatti per Singolo Anno (2021–2026)**")
                df_anni = df_periodo[
                    (df_periodo["Squadra"].isin(squadre_scelte))
                    & (df_periodo["RisultatoSquadra"].isin(risultati_attivi))
                ]
                if not df_anni.empty:
                    piv = pd.pivot_table(
                        df_anni,
                        index="Squadra",
                        columns="Anno",
                        values="ScoreReale",
                        aggfunc="count",
                        fill_value=0,
                    )
                    piv["Totale 5 Anni"] = piv.sum(axis=1)
                    st.dataframe(piv, use_container_width=True)

            # ------------------------------------------------------------------
            # PROGRESSIONE FIBONACCI DA 1 EURO A SQUADRA + BUDGET MIN 5€
            # ------------------------------------------------------------------
            st.divider()
            st.subheader(f"📐 Simulazione Metodo Fibonacci — Puntata Iniziale 1,00 € ({luogo_scelto})")
            cf1, cf2, cf3 = st.columns(3)
            puntata_base = cf1.number_input("Puntata Iniziale per Squadra (€)", min_value=1.0, max_value=100.0, value=1.0, step=1.0)
            bankroll_sq = cf2.number_input("Budget / Bankroll per Squadra (€)", min_value=5.0, max_value=5000.0, value=50.0, step=5.0)
            max_step_fib = cf3.slider("Stop-Loss Step Fibonacci Max", min_value=3, max_value=15, value=8)

            def get_fib(step_idx):
                a, b = 1, 1
                for _ in range(step_idx):
                    a, b = b, a + b
                return a

            righe_fib = []
            for sq in squadre_scelte:
                sub_sq = df_periodo[df_periodo["Squadra"] == sq].sort_values("Data").reset_index(drop=True)
                if sub_sq.empty:
                    continue
                saldo = bankroll_sq
                step = 0
                tot_puntato = 0.0
                tot_vinto = 0.0
                picco_puntata = 0.0
                cicli_chiusi = 0

                for _, rm in sub_sq.iterrows():
                    molt = get_fib(step)
                    puntata = round(puntata_base * molt, 2)
                    if puntata > saldo or step >= max_step_fib:
                        step = 0
                        puntata = min(puntata_base, saldo)
                    if puntata < 0.50:
                        break

                    picco_puntata = max(picco_puntata, puntata)
                    saldo -= puntata
                    tot_puntato += puntata

                    qs = [calcola_quota_risultato_esatto(rm, r_t) for r_t in risultati_attivi]
                    q_netta = 1.0 / sum(1.0 / q for q in qs)

                    if rm["RisultatoSquadra"] in risultati_attivi:
                        vincita = round(puntata * q_netta, 2)
                        saldo += vincita
                        tot_vinto += vincita
                        step = 0
                        cicli_chiusi += 1
                    else:
                        step += 1

                utile_sq = round(saldo - bankroll_sq, 2)
                roi_sq = (utile_sq / tot_puntato * 100.0) if tot_puntato > 0 else 0.0
                righe_fib.append(
                    {
                        "Squadra": sq,
                        "Budget Iniziale (€)": round(bankroll_sq, 2),
                        "Totale Scommesso (€)": round(tot_puntato, 2),
                        "Totale Incassato (€)": round(tot_vinto, 2),
                        "Puntata Max Raggiunta (€)": round(picco_puntata, 2),
                        "Cicli Vinti": cicli_chiusi,
                        "Saldo Finale (€)": round(saldo, 2),
                        "Utile / Perdita (€)": utile_sq,
                        "ROI %": round(roi_sq, 1),
                    }
                )

            df_fib = pd.DataFrame(righe_fib)
            if not df_fib.empty:
                tot_b = df_fib["Budget Iniziale (€)"].sum()
                tot_s = df_fib["Saldo Finale (€)"].sum()
                tot_u = round(tot_s - tot_b, 2)
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("💼 Budget Totale Allocato", f"€ {tot_b:,.2f}", f"{len(df_fib)} squadre x €{bankroll_sq:.0f}")
                m2.metric("💰 Saldo Finale Simulato", f"€ {tot_s:,.2f}", f"{tot_u:+.2f} €")
                m3.metric("🎲 Volume Giocate Fibonacci", f"€ {df_fib['Totale Scommesso (€)'].sum():,.2f}")
                m4.metric("🏆 Cicli Fibonacci Chiusi", f"{int(df_fib['Cicli Vinti'].sum())}")

                st.dataframe(df_fib, use_container_width=True, hide_index=True)
