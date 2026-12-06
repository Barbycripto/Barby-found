import json
import os
import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import ccxt
import requests
import plotly.graph_objects as go
from statsmodels.tsa.stattools import coint

st.set_page_config(page_title="Quant Multi-Asset & Calcio 2-1", layout="wide")

WALLET_FILE = "paper_wallet.json"

def carica_wallet():
    if os.path.exists(WALLET_FILE):
        with open(WALLET_FILE, "r") as f:
            return json.load(f)
    return {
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
        "storico_equity": [],
        "log": []
    }

def calcola_vip(volume):
    if volume >= 10_000_000:
        return "VIP 4", "0.020%", "0.040%"
    elif volume >= 5_000_000:
        return "VIP 3", "0.040%", "0.050%"
    elif volume >= 1_000_000:
        return "VIP 2", "0.060%", "0.075%"
    elif volume >= 250_000:
        return "VIP 1", "0.080%", "0.090%"
    return "Base", "0.100%", "0.100%"

st.title("🤖 Quant Multi-Asset Paper Bot & Analisi Calcio 2-1")

col_top1, col_top2 = st.columns([4, 1])
with col_top2:
    if st.button("🔄 Aggiorna Live", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

tab1, tab2, tab3 = st.tabs([
    "📡 Live Paper Bot (80 Coppie + BTC Scalper)",
    "🧪 Backtest Manuale Coppie",
    "⚽ Statistiche 2-1 + Fibonacci (Live & Storico)"
])

with tab1:
    wallet = carica_wallet()
    cap_init = wallet.get("capitale_iniziale", 10000.0)
    cap_disp = wallet.get("capitale_disponibile", 10000.0)
    vol_30g = wallet.get("volume_30gg_usd", 0.0)
    comm_tot = wallet.get("commissioni_totali_usd", 0.0)
    vip_nome, fee_m, fee_t = calcola_vip(vol_30g)

    capitale_impegnato = sum(p.get("allocazione", 0) for p in wallet.get("posizioni_aperte", [])) + sum(l.get("costo_usd", 0) for l in wallet.get("btc_lotti", []))
    patrimonio_stimato = cap_disp + capitale_impegnato
    pnl_totale = patrimonio_stimato - cap_init

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Patrimonio Totale", f"${patrimonio_stimato:,.2f}", f"${pnl_totale:+,.2f}")
    c2.metric("Capitale Liquido", f"${cap_disp:,.2f}")
    c3.metric("Livello Commissioni", vip_nome, f"Maker {fee_m} | Taker {fee_t}")
    c4.metric("Volume 30gg / Fee Pagate", f"${vol_30g:,.0f}", f"-${comm_tot:,.2f} fee", delta_color="inverse")

    st.divider()
    st.subheader("📈 Curva dell'Equity del Portafoglio")

    storico_eq = wallet.get("storico_equity", [])
    if len(storico_eq) >= 2:
        df_eq = pd.DataFrame(storico_eq)
        eq_iniziale = df_eq["equity"].iloc[0]
        eq_attuale = df_eq["equity"].iloc[-1]
        var_pct = ((eq_attuale - eq_iniziale) / eq_iniziale) * 100 if eq_iniziale > 0 else 0

        col_eq1, col_eq2 = st.columns(2)
        col_eq1.metric("Equity Attuale", f"${eq_attuale:,.2f}", f"{var_pct:+.2f}%")
        col_eq2.metric("Rilevazioni Registrate", f"{len(df_eq)} cicli")

        fig_eq = go.Figure()
        fig_eq.add_trace(go.Scatter(
            x=df_eq["ts"],
            y=df_eq["equity"],
            mode="lines+markers",
            name="Equity ($)",
            line=dict(color="#00CC96", width=2.5),
            fill="tozeroy",
            fillcolor="rgba(0, 204, 150, 0.12)"
        ))
        fig_eq.update_layout(
            height=300,
            margin=dict(l=10, r=10, t=20, b=20),
            xaxis_title="Data / Ora (UTC)",
            yaxis_title="Valore Portafoglio ($)",
            hovermode="x unified"
        )
        st.plotly_chart(fig_eq, use_container_width=True)
    else:
        st.info("⏳ Raccolta dati in corso: il grafico dell'equity apparirà automaticamente dopo i primi 2 cicli del bot.")

    st.divider()
    st.subheader("⚡ Scalper BTC Live (Obiettivo 1.000 Operazioni a +0,10%)")
    b1, b2, b3 = st.columns(3)
    btc_comp = wallet.get("btc_trade_completati", 0)
    btc_prof = wallet.get("btc_profitto_totale", 0.0)
    btc_lotti = wallet.get("btc_lotti", [])

    b1.metric("Operazioni BTC Completate", f"{btc_comp} / 1.000")
    b2.metric("Profitto Cumulato BTC", f"${btc_prof:+,.2f}")
    b3.metric("Lotti BTC Attivi", f"{len(btc_lotti)} / 8")

    if btc_lotti:
        st.dataframe(pd.DataFrame(btc_lotti), use_container_width=True)

    st.divider()
    st.subheader("🕯️ Monitoraggio Tempo Reale Coppie (Candele 15m)")
    coppia_scelta = st.selectbox(
        "Scegli coppia da osservare live:",
        ["SOL/USDT vs NEAR/USDT", "BTC/USDT vs ETH/USDT", "AVAX/USDT vs DOT/USDT", "LINK/USDT vs UNI/USDT", "ARB/USDT vs OP/USDT"]
    )
    sa_sel, sb_sel = coppia_scelta.split(" vs ")

    try:
        @st.cache_data(ttl=120)
        def carica_candele_coppia(sa, sb):
            ex = ccxt.kraken({"enableRateLimit": True})
            markets = ex.load_markets()
            sa_ok = sa if sa in markets else sa.replace("/USDT", "/USD")
            sb_ok = sb if sb in markets else sb.replace("/USDT", "/USD")
            ra = ex.fetch_ohlcv(sa_ok, timeframe="15m", limit=60)
            rb = ex.fetch_ohlcv(sb_ok, timeframe="15m", limit=60)
            dfa = pd.DataFrame(ra, columns=["ts", "o", "h", "l", "c", "v"])
            dfb = pd.DataFrame(rb, columns=["ts", "o", "h", "l", "c", "v"])
            dfa["time"] = pd.to_datetime(dfa["ts"], unit="ms")
            return dfa, dfb

        dfa, dfb = carica_candele_coppia(sa_sel, sb_sel)
        spread_o = (dfa["o"] / dfa["o"].iloc[0]) - (dfb["o"] / dfb["o"].iloc[0])
        spread_h = (dfa["h"] / dfa["h"].iloc[0]) - (dfb["l"] / dfb["l"].iloc[0])
        spread_l = (dfa["l"] / dfa["l"].iloc[0]) - (dfb["h"] / dfb["h"].iloc[0])
        spread_c = (dfa["c"] / dfa["c"].iloc[0]) - (dfb["c"] / dfb["c"].iloc[0])

        z_live = ((spread_c - spread_c.rolling(24).mean()) / spread_c.rolling(24).std()).iloc[-1]
        _, p_live, _ = coint(dfa["c"], dfb["c"])

        m1, m2, m3 = st.columns(3)
        m1.metric(f"Prezzo {sa_sel}", f"${dfa['c'].iloc[-1]:,.4f}")
        m2.metric(f"Prezzo {sb_sel}", f"${dfb['c'].iloc[-1]:,.4f}")
        m3.metric("Z-Score Live", f"{z_live:+.2f}", f"p-val: {p_live:.3f}")

        fig_candle = go.Figure(data=[go.Candlestick(
            x=dfa["time"],
            open=(spread_o - spread_c.mean()) / spread_c.std(),
            high=(spread_h - spread_c.mean()) / spread_c.std(),
            low=(spread_l - spread_c.mean()) / spread_c.std(),
            close=(spread_c - spread_c.mean()) / spread_c.std(),
            name="Z-Score Candele"
        )])
        fig_candle.update_layout(
            title=f"Andamento a Candele dello Spread: {coppia_scelta}",
            xaxis_rangeslider_visible=False,
            height=380
        )
        st.plotly_chart(fig_candle, use_container_width=True)
    except Exception as e:
        st.info(f"Caricamento candele in corso... ({e})")

    col_pos1, col_pos2 = st.columns(2)
    with col_pos1:
        st.subheader("🟢 Posizioni Aperte")
        if wallet.get("posizioni_aperte"):
            st.dataframe(pd.DataFrame(wallet["posizioni_aperte"]), use_container_width=True)
        else:
            st.caption("Nessuna posizione aperta al momento.")

    with col_pos2:
        st.subheader("⏳ Ordini Limite in Attesa")
        if wallet.get("ordini_limite"):
            st.dataframe(pd.DataFrame(wallet["ordini_limite"]), use_container_width=True)
        else:
            st.caption("Nessun ordine limite in coda.")

    st.subheader("📜 Storico Operazioni Chiuse")
    if wallet.get("storico_trade"):
        st.dataframe(pd.DataFrame(wallet["storico_trade"]), use_container_width=True)
    else:
        st.caption("Nessuna operazione ancora chiusa.")

st.subheader("📜 Ultimi Log del Bot")
for riga in [r for r in wallet.get("log", []) if "bybit" not in r.lower()]:
    st.text(riga)

with tab2:
    st.subheader("🧪 Backtest Storico su Singola Coppia")
    col_b1, col_b2, col_b3 = st.columns(3)
    asset_1 = col_b1.text_input("Asset A (es. GC=F, EURUSD=X)", "GC=F")
    asset_2 = col_b2.text_input("Asset B (es. SI=F, GBPUSD=X)", "SI=F")
    soglia_z_bt = col_b3.slider("Soglia ingresso Z-Score", 1.5, 3.0, 2.0, 0.1)

    if st.button("Avvia Backtest"):
        df1 = yf.download(asset_1, period="60d", interval="1h", progress=False)["Close"]
        df2 = yf.download(asset_2, period="60d", interval="1h", progress=False)["Close"]
        if isinstance(df1, pd.DataFrame):
            df1 = df1.iloc[:, 0]
        if isinstance(df2, pd.DataFrame):
            df2 = df2.iloc[:, 0]
        df_unito = pd.concat([df1, df2], axis=1).dropna()
        df_unito.columns = ["A", "B"]

        if len(df_unito) > 50:
            _, p_val, _ = coint(df_unito["A"], df_unito["B"])
            spread = (df_unito["A"] / df_unito["A"].iloc[0]) - (df_unito["B"] / df_unito["B"].iloc[0])
            z = (spread - spread.rolling(48).mean()) / spread.rolling(48).std()

            st.metric("P-Value Cointegrazione (Engle-Granger)", f"{p_val:.4f}", "Cointegrata" if p_val < 0.05 else "Non Cointegrata")
            fig_bt = go.Figure()
            fig_bt.add_trace(go.Scatter(x=z.index, y=z, name="Z-Score"))
            fig_bt.add_hline(y=soglia_z_bt, line_dash="dash", line_color="red")
            fig_bt.add_hline(y=-soglia_z_bt, line_dash="dash", line_color="green")
            fig_bt.add_hline(y=0, line_color="gray")
            st.plotly_chart(fig_bt, use_container_width=True)
        else:
            st.error("Dati insufficienti per i ticker inseriti.")

with tab3:
    st.subheader("⚽ Analisi Risultato Esatto 2-1 + Sequenza di Fibonacci")
    st.markdown("Monitoraggio statistico della frequenza del **2-1 / 1-2** su 6 campionati europei con calcolo della progressione di **Fibonacci** sui ritardi.")

    campionati = {
        "Serie A (2026/27)": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/it.1.json",
        "Serie B (2026/27)": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/it.2.json",
        "Premier League (2026/27)": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/en.1.json",
        "La Liga (2026/27)": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/es.1.json",
        "Bundesliga (2026/27)": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/de.1.json",
        "Ligue 1 (2026/27)": "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/fr.1.json",
    }

    camp_sel = st.selectbox("Seleziona Campionato", list(campionati.keys()))
    try:
        r = requests.get(campionati[camp_sel], timeout=10)
        matches = r.json().get("matches", [])
        giocate = [m for m in matches if m.get("score", {}).get("ft")]

        if giocate:
            tot = len(giocate)
            n_21 = sum(1 for m in giocate if m["score"]["ft"] == [2, 1])
            n_12 = sum(1 for m in giocate if m["score"]["ft"] == [1, 2])
            pct = ((n_21 + n_12) / tot) * 100

            k1, k2, k3 = st.columns(3)
            k1.metric("Partite Giocate", tot)
            k2.metric("Esiti 2-1 / 1-2", f"{n_21 + n_12} ({n_21} casa | {n_12} trasf.)")
            k3.metric("Frequenza %", f"{pct:.2f}%")

            squadre = {}
            for m in giocate:
                t1, t2 = m["team1"], m["team2"]
                s = m["score"]["ft"]
                for t in (t1, t2):
                    squadre.setdefault(t, {"Giocate": 0, "Tot_2_1": 0, "Ritardo_Attuale": 0})
                squadre[t1]["Giocate"] += 1
                squadre[t2]["Giocate"] += 1
                if s in ([2, 1], [1, 2]):
                    squadre[t1]["Tot_2_1"] += 1
                    squadre[t2]["Tot_2_1"] += 1
                    squadre[t1]["Ritardo_Attuale"] = 0
                    squadre[t2]["Ritardo_Attuale"] = 0
                else:
                    squadre[t1]["Ritardo_Attuale"] += 1
                    squadre[t2]["Ritardo_Attuale"] += 1

            righe_sq = []
            fib = [1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89]
            for sq, val in squadre.items():
                freq = (val["Tot_2_1"] / val["Giocate"]) * 100 if val["Giocate"] > 0 else 0
                step_fib = fib[min(val["Ritardo_Attuale"], len(fib) - 1)]
                righe_sq.append({
                    "Squadra": sq,
                    "Giocate": val["Giocate"],
                    "Esiti 2-1/1-2": val["Tot_2_1"],
                    "Frequenza %": round(freq, 1),
                    "Ritardo Attuale": val["Ritardo_Attuale"],
                    "Moltiplicatore Fibonacci": f"{step_fib}x"
                })

            df_sq = pd.DataFrame(righe_sq).sort_values(by=["Ritardo Attuale", "Frequenza %"], ascending=False)
            st.dataframe(df_sq, use_container_width=True)
        else:
            st.info("Nessuna partita ancora registrata per questa stagione nel feed selezionato.")
    except Exception as e:
        st.warning(f"Impossibile recuperare i dati live del campionato: {e}")
