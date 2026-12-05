import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.tsa.stattools import coint
import yfinance as yf

st.set_page_config(page_title="Quant Pairs & Crypto Lab", layout="wide")
st.title("📈 Quant Pairs Trading & Crypto Lab")
st.markdown(
    "Simulatore interattivo di arbitraggio statistico su **Azioni** e **Criptovalute 24/7** con segnali operativi."
)

# Sidebar - Selezione Mercato
st.sidebar.header("🌐 Seleziona Mercato")
mercato = st.sidebar.radio(
    "Asset Class",
    ["Azioni USA", "Criptovalute 24/7"],
    index=1
)

st.sidebar.header("⚙️ Parametri Strategia")
if mercato == "Azioni USA":
    default_a = "KO"
    default_b = "PEP"
    giorni_anno = 252
    default_z_in = 1.5
    default_comm = 0.05
    help_text = "Usa ticker Yahoo Finance (es. KO, PEP, XOM, CVX, V, MA)"
else:
    default_a = "ETH-USD"
    default_b = "SOL-USD"
    giorni_anno = 365
    default_z_in = 2.0
    default_comm = 0.10
    help_text = "Usa ticker crypto con -USD (es. BTC-USD, ETH-USD, SOL-USD, AVAX-USD)"

ticker1 = st.sidebar.text_input("Asset A", default_a, help=help_text).upper().strip()
ticker2 = st.sidebar.text_input("Asset B", default_b, help=help_text).upper().strip()
periodo = st.sidebar.selectbox("Periodo storico", ["6mo", "1y", "2y", "5y"], index=2)
capitale_iniziale = st.sidebar.number_input("Capitale Simulato ($)", 100.0, 1000000.0, 1000.0, 100.0)

st.sidebar.subheader("Parametri Statistici")
finestra = st.sidebar.slider("Finestra Mobile (giorni)", 10, 100, 30)
soglia_ingresso = st.sidebar.slider("Soglia Ingresso (Z-Score)", 1.0, 3.0, default_z_in, 0.1)
soglia_uscita = st.sidebar.slider("Soglia Uscita (Z-Score)", 0.0, 1.0, 0.2, 0.1)
stop_loss_z = st.sidebar.slider("Stop-Loss (Z-Score)", 2.5, 5.0, 3.5, 0.1)
commissione = st.sidebar.number_input("Commissione per trade (%)", 0.0, 1.0, default_comm, 0.01) / 100


@st.cache_data(ttl=3600)
def scarica_dati(t1, t2, per):
    dati = yf.download([t1, t2], period=per, progress=False)["Close"]
    if isinstance(dati, pd.Series):
        return pd.DataFrame()
    return dati.dropna()


try:
    df = scarica_dati(ticker1, ticker2, periodo)

    if df.empty or len(df.columns) < 2 or ticker1 not in df.columns or ticker2 not in df.columns:
        st.error(f"Impossibile trovare dati validi per {ticker1} e {ticker2}. Controlla i simboli (es. BTC-USD per le crypto).")
    else:
        # 1. Test di Cointegrazione (Engle-Granger)
        _, p_value, _ = coint(df[ticker1], df[ticker2])

        st.subheader("🔬 1. Verifica Statistica (Cointegrazione)")
        if p_value < 0.05:
            st.success(f"✅ **COPPIA VALIDATA (p-value = {p_value:.4f} < 0.05):** {ticker1} e {ticker2} mostrano un legame statistico solido per il ritorno alla media.")
        else:
            st.warning(f"⚠️ **ATTENZIONE (p-value = {p_value:.4f} >= 0.05):** {ticker1} e {ticker2} non sono cointegrati in questo periodo. Il rischio di divergenza prolungata è elevato.")

        # 2. Calcolo Spread e Z-Score
        df["Norm_A"] = (df[ticker1] / df[ticker1].iloc[0]) * 100
        df["Norm_B"] = (df[ticker2] / df[ticker2].iloc[0]) * 100
        df["Spread"] = df["Norm_A"] - df["Norm_B"]
        df["Media"] = df["Spread"].rolling(window=finestra).mean()
        df["Std"] = df["Spread"].rolling(window=finestra).std()
        df["Z_Score"] = (df["Spread"] - df["Media"]) / df["Std"]

        # 3. Logica Segnali con Stop-Loss
        posizione = 0
        posizioni = []
        eventi = []

        for idx, z in df["Z_Score"].items():
            if pd.isna(z):
                posizioni.append(0)
                eventi.append("")
                continue

            azione = ""
            if posizione != 0 and abs(z) > stop_loss_z:
                posizione = 0
                azione = "🛑 STOP-LOSS (Chiusura)"
            elif posizione == 0:
                if z > soglia_ingresso:
                    posizione = -1
                    azione = f"🔴 VENDI {ticker1} / COMPRA {ticker2}"
                elif z < -soglia_ingresso:
                    posizione = 1
                    azione = f"🟢 COMPRA {ticker1} / VENDI {ticker2}"
            elif posizione == -1 and z <= soglia_uscita:
                posizione = 0
                azione = "⚪ CHIUDI POSIZIONE (Target)"
            elif posizione == 1 and z >= -soglia_uscita:
                posizione = 0
                azione = "⚪ CHIUDI POSIZIONE (Target)"

            posizioni.append(posizione)
            eventi.append(azione)

        df["Posizione"] = posizioni
        df["Evento"] = eventi

        # 4. Stato Operativo di Oggi
        ultimo_z = df["Z_Score"].iloc[-1]
        ultima_pos = df["Posizione"].iloc[-1]
        prezzo_a = df[ticker1].iloc[-1]
        prezzo_b = df[ticker2].iloc[-1]
        quota_singola = capitale_iniziale / 2.0
        qty_a = quota_singola / prezzo_a
        qty_b = quota_singola / prezzo_b

        st.subheader("📡 2. Segnale Operativo Attuale (Oggi)")
        c1, c2, c3 = st.columns([2, 1, 1])

        with c1:
            if abs(ultimo_z) > stop_loss_z:
                st.error(f"🛑 **STOP-LOSS ATTIVO (Z-Score: {ultimo_z:.2f})** — Resta fuori dal mercato.")
            elif ultima_pos == 1:
                st.success(f"🟢 **LONG SPREAD (Z-Score: {ultimo_z:.2f})**

Compra **{qty_a:.4f} {ticker1}** (${quota_singola:.0f}) e Vendi **{qty_b:.4f} {ticker2}** (${quota_singola:.0f})")
            elif ultima_pos == -1:
                st.error(f"🔴 **SHORT SPREAD (Z-Score: {ultimo_z:.2f})**

Vendi **{qty_a:.4f} {ticker1}** (${quota_singola:.0f}) e Compra **{qty_b:.4f} {ticker2}** (${quota_singola:.0f})")
            else:
                st.info(f"⏳ **ATTENDI / NEUTRALE (Z-Score: {ultimo_z:.2f})**

Nessuna anomalia estrema rilevata. Mantieni liquidità.")

        c2.metric(f"Prezzo {ticker1}", f"${prezzo_a:,.2f}")
        c3.metric(f"Prezzo {ticker2}", f"${prezzo_b:,.2f}")

        # 5. Calcolo Rendimenti e Metriche
        ret_A = df[ticker1].pct_change()
        ret_B = df[ticker2].pct_change()
        trades = df["Posizione"].diff().abs().fillna(0)

        df["Rendimento_Strategia"] = (df["Posizione"].shift(1) * 0.5 * (ret_A - ret_B)) - (trades * commissione * 0.5)
        df["Rendimento_Strategia"] = df["Rendimento_Strategia"].fillna(0)
        df["Equity_Curve"] = (1 + df["Rendimento_Strategia"]).cumprod() * capitale_iniziale

        rendimento_totale = ((df["Equity_Curve"].iloc[-1] / capitale_iniziale) - 1) * 100
        std_ret = df["Rendimento_Strategia"].std()
        sharpe_ratio = (df["Rendimento_Strategia"].mean() / std_ret) * np.sqrt(giorni_anno) if std_ret != 0 else 0
        rolling_max = df["Equity_Curve"].cummax()
        drawdown = (df["Equity_Curve"] - rolling_max) / rolling_max
        max_drawdown = drawdown.min() * 100
        num_operazioni = int(trades.sum() / 2)

        st.subheader("📊 3. Performance Storica Simulata")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Rendimento Totale", f"{rendimento_totale:.2f}%", f"${df['Equity_Curve'].iloc[-1] - capitale_iniziale:,.2f}")
        m2.metric("Sharpe Ratio", f"{sharpe_ratio:.2f}")
        m3.metric("Max Drawdown", f"{max_drawdown:.2f}%")
        m4.metric("Cicli Completati", f"{num_operazioni}")

        # Grafico Equity Curve
        fig_eq = go.Figure()
        fig_eq.add_trace(go.Scatter(x=df.index, y=df["Equity_Curve"], mode="lines", name="Capitale", line=dict(color="#00CC96", width=2)))
        fig_eq.update_layout(title="Andamento Capitale Simulato ($)", height=320, margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig_eq, use_container_width=True)

        # Grafico Z-Score
        fig_z = go.Figure()
        fig_z.add_trace(go.Scatter(x=df.index, y=df["Z_Score"], mode="lines", name="Z-Score", line=dict(color="#636EFA")))
        fig_z.add_hline(y=soglia_ingresso, line_dash="dash", line_color="orange", annotation_text="Short")
        fig_z.add_hline(y=-soglia_ingresso, line_dash="dash", line_color="green", annotation_text="Long")
        fig_z.add_hline(y=stop_loss_z, line_dash="dot", line_color="red", annotation_text="Stop-Loss")
        fig_z.add_hline(y=-stop_loss_z, line_dash="dot", line_color="red")
        fig_z.add_hline(y=0, line_color="gray", line_width=1)
        fig_z.update_layout(title="Z-Score e Soglie Operative", height=300, margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig_z, use_container_width=True)

        # 6. Registro Cronologico Segnali
        st.subheader("📜 4. Ultimi 15 Segnali Generati")
        storico_segnali = df[df["Evento"] != ""][[ticker1, ticker2, "Z_Score", "Evento"]].tail(15).iloc[::-1]
        if storico_segnali.empty:
            st.write("Nessun segnale generato con i parametri attuali.")
        else:
            storico_segnali.index = storico_segnali.index.strftime("%Y-%m-%d")
            st.dataframe(storico_segnali, use_container_width=True)

except Exception as e:
    st.error(f"Errore durante l'elaborazione: {e}")
