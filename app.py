import json
import os
import ccxt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.tsa.stattools import coint
import yfinance as yf

st.set_page_config(page_title="BarbyFound Quant Lab", layout="wide")
st.title("📈 BarbyFound Quant & Auto-Bot Lab")

tab1, tab2 = st.tabs([
    "🤖 Portafoglio Bot Live (32 Coppie)",
    "📊 Laboratorio & Backtest Manuale",
])

with tab1:
    st.subheader("🤖 Stato Portafoglio Virtuale Automatizzato (Kraken Live)")
    st.caption(
        "Scansione automatica ogni 15 minuti su 32 coppie cripto ad alta"
        " liquidità • Ordini Limite Range ±0,15% • Commissioni Maker 0,10%"
    )

    wallet_path = "paper_wallet.json"
    if os.path.exists(wallet_path):
        with open(wallet_path, "r") as f:
            wallet = json.load(f)

        cap_init = wallet.get("capitale_iniziale", 10000.0)
        liq = wallet.get("liquidita", 10000.0)
        aperte = wallet.get("posizioni_aperte", [])
        pendenti = wallet.get("ordini_pendenti", [])
        chiusi = wallet.get("storico_chiusi", [])
        logs = wallet.get("log", [])
        ultimo_agg = wallet.get("ultimo_aggiornamento", "N/D")

        valore_aperte = sum(p.get("valore_usd", 0) * 2 for p in aperte)
        patrimonio_tot = liq + valore_aperte
        var_pct = ((patrimonio_tot / cap_init) - 1) * 100

        num_chiusi = len(chiusi)
        if num_chiusi > 0:
            vincenti = sum(1 for c in chiusi if c.get("PnL Netto ($)", 0) > 0)
            win_rate = (vincenti / num_chiusi) * 100
            margine_medio = np.mean([c.get("Rendimento %", 0) for c in chiusi])
        else:
            win_rate = 0.0
            margine_medio = 0.0

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Patrimonio Totale", f"${patrimonio_tot:,.2f}", f"{var_pct:+.2f}%")
        c2.metric("Liquidità Disponibile", f"${liq:,.2f}")
        c3.metric("Win Rate (%)", f"{win_rate:.1f}%", f"{num_chiusi} chiusi")
        c4.metric("Margine Medio / Trade", f"{margine_medio:+.2f}%")

        st.caption(f"⏱️ Ultimo controllo automatico: **{ultimo_agg}**")

        st.markdown("---")
        st.subheader("📈 Andamento Capitale e Rendimento Operazioni")
        if num_chiusi > 0:
            df_chiusi = pd.DataFrame(chiusi).iloc[::-1].reset_index(drop=True)
            df_chiusi["Capitale Cumulato"] = cap_init + df_chiusi["PnL Netto ($)"].cumsum()
            df_chiusi["Trade #"] = df_chiusi.index + 1

            col_g1, col_g2 = st.columns(2)
            with col_g1:
                fig_bot = go.Figure()
                fig_bot.add_trace(
                    go.Scatter(
                        x=df_chiusi["Trade #"],
                        y=df_chiusi["Capitale Cumulato"],
                        mode="lines+markers",
                        name="Patrimonio ($)",
                        line=dict(color="#00CC96", width=3),
                    )
                )
                fig_bot.add_hline(
                    y=cap_init,
                    line_dash="dash",
                    line_color="gray",
                    annotation_text="Iniziale $10k",
                )
                fig_bot.update_layout(
                    title="Curva del Patrimonio ($)",
                    height=280,
                    margin=dict(l=10, r=10, t=35, b=10),
                )
                st.plotly_chart(fig_bot, use_container_width=True)

            with col_g2:
                colori_barre = [
                    "#00CC96" if x >= 0 else "#EF553B"
                    for x in df_chiusi["PnL Netto ($)"]
                ]
                fig_bar = go.Figure()
                fig_bar.add_trace(
                    go.Bar(
                        x=df_chiusi["Coppia"],
                        y=df_chiusi["PnL Netto ($)"],
                        marker_color=colori_barre,
                        name="PnL ($)",
                    )
                )
                fig_bar.update_layout(
                    title="Profitto / Perdita per Trade ($)",
                    height=280,
                    margin=dict(l=10, r=10, t=35, b=10),
                )
                st.plotly_chart(fig_bar, use_container_width=True)
        else:
            fig_init = go.Figure()
            fig_init.add_trace(
                go.Scatter(
                    x=["Avvio", "Ora"],
                    y=[cap_init, patrimonio_tot],
                    mode="lines+markers",
                    line=dict(color="#00CC96", width=3),
                )
            )
            fig_init.update_layout(
                title="Curva del Patrimonio (In attesa della prima operazione chiusa)",
                height=220,
                margin=dict(l=10, r=10, t=35, b=10),
            )
            st.plotly_chart(fig_init, use_container_width=True)

        st.markdown("---")
        st.subheader("📡 Radar Live Z-Score (Top Coppie Monitorate)")

        @st.cache_data(ttl=300)
        def calcola_radar_live():
            ex = ccxt.kraken({"enableRateLimit": True})
            coppie_radar = [
                ("BTC/USD", "ETH/USD"),
                ("ETH/USD", "SOL/USD"),
                ("SOL/USD", "AVAX/USD"),
                ("LINK/USD", "DOT/USD"),
                ("ADA/USD", "XRP/USD"),
                ("SOL/USD", "NEAR/USD"),
                ("AVAX/USD", "DOT/USD"),
                ("LINK/USD", "UNI/USD"),
            ]
            cache = {}
            risultati = []
            for a, b in coppie_radar:
                try:
                    for s in (a, b):
                        if s not in cache:
                            raw = ex.fetch_ohlcv(s, timeframe="15m", limit=55)
                            cache[s] = pd.Series([x[4] for x in raw])
                    sa, sb = cache[a], cache[b]
                    na = (sa / sa.iloc[0]) * 100
                    nb = (sb / sb.iloc[0]) * 100
                    sp = na - nb
                    z = (sp.iloc[-1] - sp.rolling(48).mean().iloc[-1]) / sp.rolling(48).std().iloc[-1]
                    risultati.append({"Coppia": f"{a.split('/')[0]}/{b.split('/')[0]}", "Z-Score": round(float(z), 2)})
                except Exception:
                    continue
            return pd.DataFrame(risultati)

        df_radar = calcola_radar_live()
        if not df_radar.empty:
            df_radar = df_radar.sort_values(by="Z-Score", key=abs, ascending=True)
            colori_z = [
                "#EF553B" if z > 1.75 else ("#00CC96" if z < -1.75 else "#636EFA")
                for z in df_radar["Z-Score"]
            ]
            fig_radar = go.Figure()
            fig_radar.add_trace(
                go.Bar(
                    y=df_radar["Coppia"],
                    x=df_radar["Z-Score"],
                    orientation="h",
                    marker_color=colori_z,
                )
            )
            fig_radar.add_vline(x=1.75, line_dash="dash", line_color="red", annotation_text="Short +1.75")
            fig_radar.add_vline(x=-1.75, line_dash="dash", line_color="green", annotation_text="Long -1.75")
            fig_radar.add_vline(x=0, line_color="gray", line_width=1)
            fig_radar.update_layout(
                height=280,
                margin=dict(l=10, r=10, t=20, b=10),
                xaxis_title="Z-Score Attuale (15m)",
            )
            st.plotly_chart(fig_radar, use_container_width=True)

        st.markdown("---")
        st.subheader("📌 Ordini Limite in Attesa nel Range (±0,15%)")
        if pendenti:
            st.dataframe(pd.DataFrame(pendenti), use_container_width=True, hide_index=True)
        else:
            st.info("Nessun ordine Limite in attesa al momento.")

        st.subheader("📂 Posizioni Aperte a Mercato")
        if aperte:
            st.dataframe(pd.DataFrame(aperte), use_container_width=True, hide_index=True)
        else:
            st.write("Nessuna posizione aperta al momento.")

        st.subheader("💰 Storico Operazioni Chiuse")
        if chiusi:
            st.dataframe(pd.DataFrame(chiusi), use_container_width=True, hide_index=True)
        else:
            st.write("Nessuna operazione ancora chiusa.")

        st.subheader("📝 Ultimi Log del Bot")
        for riga in logs[:15]:
            st.text(riga)
    else:
        st.warning("Portafoglio non ancora inizializzato. Avvia il workflow su GitHub Actions.")

with tab2:
    st.sidebar.header("🌐 Mercato & Capitale (Backtest)")
    mercato = st.sidebar.radio("Seleziona Mercato", ["Azioni USA", "Criptovalute 24/7"], index=1)
    capitale = st.sidebar.number_input("Capitale Simulato ($)", min_value=100, max_value=1000000, value=1000, step=100)

    st.sidebar.header("⚙️ Parametri Coppia")
    if mercato == "Criptovalute 24/7":
        ticker1 = st.sidebar.text_input("Crypto A", "ETH-USD").upper()
        ticker2 = st.sidebar.text_input("Crypto B", "SOL-USD").upper()
        default_z_in = 1.75
        default_comm = 0.10
    else:
        ticker1 = st.sidebar.text_input("Azione A", "XOM").upper()
        ticker2 = st.sidebar.text_input("Azione B", "CVX").upper()
        default_z_in = 1.5
        default_comm = 0.05

    periodo = st.sidebar.selectbox("Periodo storico", ["6mo", "1y", "2y", "5y"], index=1)
    finestra = st.sidebar.slider("Finestra Mobile (giorni)", 10, 100, 30)
    soglia_ingresso = st.sidebar.slider("Soglia Ingresso (Z-Score)", 1.0, 3.0, default_z_in, 0.1)
    soglia_uscita = st.sidebar.slider("Soglia Uscita (Z-Score)", 0.0, 1.0, 0.15, 0.05)
    stop_loss_z = st.sidebar.slider("Stop-Loss (Z-Score)", 2.5, 5.0, 3.2, 0.1)
    commissione = st.sidebar.number_input("Commissione per trade (%)", 0.0, 1.0, default_comm, 0.01) / 100

    @st.cache_data(ttl=3600)
    def scarica_dati(t1, t2, per):
        dati = yf.download([t1, t2], period=per, progress=False)["Close"]
        return dati.dropna()

    try:
        df = scarica_dati(ticker1, ticker2, periodo)
        if df.empty or len(df.columns) < 2:
            st.error("Dati non validi per i simboli inseriti.")
        else:
            _, p_value, _ = coint(df[ticker1], df[ticker2])
            if p_value < 0.05:
                st.success(f"✅ COPPIA VALIDATA (p-value = {p_value:.4f} < 0.05)")
            else:
                st.warning(f"⚠️ ATTENZIONE (p-value = {p_value:.4f} ≥ 0.05)")

            df["Norm_A"] = (df[ticker1] / df[ticker1].iloc[0]) * 100
            df["Norm_B"] = (df[ticker2] / df[ticker2].iloc[0]) * 100
            df["Spread"] = df["Norm_A"] - df["Norm_B"]
            df["Media"] = df["Spread"].rolling(window=finestra).mean()
            df["Std"] = df["Spread"].rolling(window=finestra).std()
            df["Z_Score"] = (df["Spread"] - df["Media"]) / df["Std"]

            posizione = 0
            posizioni = []
            for z in df["Z_Score"]:
                if pd.isna(z):
                    posizioni.append(0)
                    continue
                if posizione != 0 and abs(z) > stop_loss_z:
                    posizione = 0
                elif posizione == 0:
                    if z > soglia_ingresso:
                        posizione = -1
                    elif z < -soglia_ingresso:
                        posizione = 1
                elif (posizione == -1 and z <= soglia_uscita) or (posizione == 1 and z >= -soglia_uscita):
                    posizione = 0
                posizioni.append(posizione)

            df["Posizione"] = posizioni
            ret_A = df[ticker1].pct_change()
            ret_B = df[ticker2].pct_change()
            trades = df["Posizione"].diff().abs().fillna(0)
            df["Rendimento_Strategia"] = (df["Posizione"].shift(1) * (ret_A - ret_B)) - (trades * commissione)
            df["Rendimento_Strategia"] = df["Rendimento_Strategia"].fillna(0)
            df["Equity_Curve"] = (1 + df["Rendimento_Strategia"]).cumprod() * capitale

            fig_eq = go.Figure()
            fig_eq.add_trace(go.Scatter(x=df.index, y=df["Equity_Curve"], mode="lines", name="Capitale", line=dict(color="#00CC96", width=2)))
            fig_eq.update_layout(title="Curva dei Profitti Storica", height=300, margin=dict(l=10, r=10, t=35, b=10))
            st.plotly_chart(fig_eq, use_container_width=True)

            fig_z = go.Figure()
            fig_z.add_trace(go.Scatter(x=df.index, y=df["Z_Score"], mode="lines", name="Z-Score", line=dict(color="#636EFA")))
            fig_z.add_hline(y=soglia_ingresso, line_dash="dash", line_color="orange")
            fig_z.add_hline(y=-soglia_ingresso, line_dash="dash", line_color="green")
            fig_z.add_hline(y=0, line_color="gray", line_width=1)
            fig_z.update_layout(title="Andamento Z-Score", height=250, margin=dict(l=10, r=10, t=35, b=10))
            st.plotly_chart(fig_z, use_container_width=True)
    except Exception as e:
        st.error(f"Errore: {e}")
