import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.tsa.stattools import coint
import yfinance as yf

st.set_page_config(page_title="Quant Pairs Trading Pro", layout="wide")
st.title("📈 Quant Pairs Trading & Crypto Lab")
st.markdown(
    "Simulatore quantitativo di arbitraggio statistico con test di"
    " cointegrazione e segnali operativi."
)

# Sidebar - Selezione Mercato
st.sidebar.header("🌐 Mercato & Capitale")
mercato = st.sidebar.radio(
    "Seleziona Mercato", ["Azioni USA", "Criptovalute 24/7"], index=1
)
capitale = st.sidebar.number_input(
    "Capitale Simulato ($)", min_value=100, max_value=1000000, value=1000, step=100
)

st.sidebar.header("⚙️ Parametri Coppia")
if mercato == "Criptovalute 24/7":
    ticker1 = st.sidebar.text_input(
        "Crypto A (es. ETH-USD, BTC-USD)", "ETH-USD"
    ).upper()
    ticker2 = st.sidebar.text_input(
        "Crypto B (es. SOL-USD, ADA-USD)", "SOL-USD"
    ).upper()
    giorni_anno = 365
    default_z_in = 2.0
    default_comm = 0.10
else:
    ticker1 = st.sidebar.text_input("Azione A (es. KO, XOM, V)", "XOM").upper()
    ticker2 = st.sidebar.text_input("Azione B (es. PEP, CVX, MA)", "CVX").upper()
    giorni_anno = 252
    default_z_in = 1.5
    default_comm = 0.05

periodo = st.sidebar.selectbox(
    "Periodo storico", ["6mo", "1y", "2y", "5y"], index=1
)

st.sidebar.subheader("Parametri Statistici")
finestra = st.sidebar.slider("Finestra Mobile (giorni)", 10, 100, 30)
soglia_ingresso = st.sidebar.slider(
    "Soglia Ingresso (Z-Score)", 1.0, 3.0, default_z_in, 0.1
)
soglia_uscita = st.sidebar.slider(
    "Soglia Uscita (Z-Score)", 0.0, 1.0, 0.2, 0.1
)
stop_loss_z = st.sidebar.slider(
    "Stop-Loss (Z-Score)", 2.5, 5.0, 3.5, 0.1
)
commissione = (
    st.sidebar.number_input(
        "Commissione per trade (%)", 0.0, 1.0, default_comm, 0.01
    )
    / 100
)


@st.cache_data(ttl=3600)
def scarica_dati(t1, t2, per):
    dati = yf.download([t1, t2], period=per, progress=False)["Close"]
    return dati.dropna()


try:
    df = scarica_dati(ticker1, ticker2, periodo)

    if df.empty or len(df.columns) < 2:
        st.error(
            "Impossibile trovare dati validi. Controlla i simboli (per le crypto"
            " usa -USD, es. BTC-USD)."
        )
    else:
        # 1. Test di Cointegrazione
        _, p_value, _ = coint(df[ticker1], df[ticker2])

        st.subheader("🚦 1. Controllo Statistico della Coppia (Cointegrazione)")
        if p_value < 0.05:
            st.success(
                f"✅ **COPPIA VALIDATA (p-value = {p_value:.4f} < 0.05):** I due"
                " asset sono cointegrati. La strategia ha solide basi statistiche."
            )
        else:
            st.warning(
                f"⚠️ **ATTENZIONE (p-value = {p_value:.4f} ≥ 0.05):** I due asset non"
                " risultano cointegrati nel periodo scelto. Rischio alto di"
                " divergenza."
            )

        # 2. Calcolo Spread e Z-Score
        df["Norm_A"] = (df[ticker1] / df[ticker1].iloc[0]) * 100
        df["Norm_B"] = (df[ticker2] / df[ticker2].iloc[0]) * 100
        df["Spread"] = df["Norm_A"] - df["Norm_B"]
        df["Media"] = df["Spread"].rolling(window=finestra).mean()
        df["Std"] = df["Spread"].rolling(window=finestra).std()
        df["Z_Score"] = (df["Spread"] - df["Media"]) / df["Std"]

        # 3. Simulazione segnali con Stop-Loss
        posizione = 0
        posizioni = []
        log_segnali = []

        for idx, row in df.iterrows():
            z = row["Z_Score"]
            if pd.isna(z):
                posizioni.append(0)
                continue

            nuova_pos = posizione
            azione = None

            if posizione != 0 and abs(z) > stop_loss_z:
                nuova_pos = 0
                azione = f"🛑 STOP-LOSS (Z={z:.2f})"
            elif posizione == 0:
                if z > soglia_ingresso:
                    nuova_pos = -1
                    azione = f"🔴 VENDI {ticker1} / COMPRA {ticker2}"
                elif z < -soglia_ingresso:
                    nuova_pos = 1
                    azione = f"🟢 COMPRA {ticker1} / VENDI {ticker2}"
            elif posizione == -1 and z <= soglia_uscita:
                nuova_pos = 0
                azione = "⚪ CHIUDI POSIZIONI (Profitto)"
            elif posizione == 1 and z >= -soglia_uscita:
                nuova_pos = 0
                azione = "⚪ CHIUDI POSIZIONI (Profitto)"

            if azione:
                log_segnali.append({
                    "Data": idx.strftime("%Y-%m-%d"),
                    "Segnale": azione,
                    "Z-Score": round(z, 2),
                    f"Prezzo {ticker1}": round(float(row[ticker1]), 2),
                    f"Prezzo {ticker2}": round(float(row[ticker2]), 2),
                })

            posizione = nuova_pos
            posizioni.append(posizione)

        df["Posizione"] = posizioni

        # 4. Stato Operativo Attuale (Oggi)
        ultimo_z = float(df["Z_Score"].iloc[-1])
        prezzo_a = float(df[ticker1].iloc[-1])
        prezzo_b = float(df[ticker2].iloc[-1])
        meta_cap = capitale / 2
        qty_a = meta_cap / prezzo_a
        qty_b = meta_cap / prezzo_b

        st.subheader("🎯 2. Segnale Operativo di Oggi")
        if abs(ultimo_z) > stop_loss_z:
            st.error(
                f"🛑 **STOP-LOSS ATTIVO (Z-Score: {ultimo_z:.2f}):** Divergenza"
                " estrema. Restare fuori dal mercato o chiudere tutto."
            )
        elif ultimo_z > soglia_ingresso:
            st.error(
                f"🔴 **SEGNALE SHORT SPREAD (Z-Score: {ultimo_z:.2f}):** Vendi allo"
                f" scoperto **{qty_a:.4f} {ticker1}** (${meta_cap:.0f}) e Compra"
                f" **{qty_b:.4f} {ticker2}** (${meta_cap:.0f})."
            )
        elif ultimo_z < -soglia_ingresso:
            st.success(
                f"🟢 **SEGNALE LONG SPREAD (Z-Score: {ultimo_z:.2f}):** Compra"
                f" **{qty_a:.4f} {ticker1}** (${meta_cap:.0f}) e Vendi allo scoperto"
                f" **{qty_b:.4f} {ticker2}** (${meta_cap:.0f})."
            )
        elif abs(ultimo_z) <= soglia_uscita:
            st.info(
                f"⚪ **ZONA NEUTRA / CHIUSURA (Z-Score: {ultimo_z:.2f}):** Se hai"
                " posizioni aperte, chiudile ora per incassare. Altrimenti attendi."
            )
        else:
            st.info(
                f"⏳ **ATTENDI (Z-Score: {ultimo_z:.2f}):** Nessuna soglia"
                " raggiunta. Mantieni le eventuali posizioni in corso."
            )

        # 5. Calcolo Performance Backtest
        ret_A = df[ticker1].pct_change()
        ret_B = df[ticker2].pct_change()
        trades = df["Posizione"].diff().abs().fillna(0)
        df["Rendimento_Strategia"] = (
            df["Posizione"].shift(1) * (ret_A - ret_B)
        ) - (trades * commissione)
        df["Rendimento_Strategia"] = df["Rendimento_Strategia"].fillna(0)
        df["Equity_Curve"] = (1 + df["Rendimento_Strategia"]).cumprod() * capitale

        rendimento_totale = ((float(df["Equity_Curve"].iloc[-1]) / capitale) - 1) * 100
        std_ret = float(df["Rendimento_Strategia"].std())
        sharpe = (
            (float(df["Rendimento_Strategia"].mean()) / std_ret) * np.sqrt(giorni_anno)
            if std_ret != 0
            else 0
        )
        rolling_max = df["Equity_Curve"].cummax()
        max_dd = float(((df["Equity_Curve"] - rolling_max) / rolling_max).min()) * 100

        st.subheader("📊 3. Risultati Backtest Storico")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Capitale Finale", f"${float(df['Equity_Curve'].iloc[-1]):.2f}", f"{rendimento_totale:.2f}%")
        c2.metric("Sharpe Ratio", f"{sharpe:.2f}")
        c3.metric("Max Drawdown", f"{max_dd:.2f}%")
        c4.metric("Operazioni", f"{int(trades.sum() / 2)}")

        fig_eq = go.Figure()
        fig_eq.add_trace(
            go.Scatter(
                x=df.index,
                y=df["Equity_Curve"],
                mode="lines",
                name="Capitale",
                line=dict(color="#00CC96", width=2),
            )
        )
        fig_eq.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=20))
        st.plotly_chart(fig_eq, use_container_width=True)

        # 6. Grafico Z-Score
        st.subheader("📉 4. Andamento Z-Score e Soglie")
        fig_z = go.Figure()
        fig_z.add_trace(
            go.Scatter(
                x=df.index,
                y=df["Z_Score"],
                mode="lines",
                name="Z-Score",
                line=dict(color="#636EFA"),
            )
        )
        fig_z.add_hline(y=soglia_ingresso, line_dash="dash", line_color="orange")
        fig_z.add_hline(y=-soglia_ingresso, line_dash="dash", line_color="green")
        fig_z.add_hline(y=stop_loss_z, line_dash="dot", line_color="red")
        fig_z.add_hline(y=-stop_loss_z, line_dash="dot", line_color="red")
        fig_z.add_hline(y=0, line_color="gray", line_width=1)
        fig_z.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=20))
        st.plotly_chart(fig_z, use_container_width=True)

        # 7. Tabella Storico Segnali
        st.subheader("📋 5. Ultimi 15 Segnali Generati")
        if log_segnali:
            df_log = pd.DataFrame(log_segnali).iloc[::-1].head(15)
            st.dataframe(df_log, use_container_width=True, hide_index=True)
        else:
            st.write("Nessun segnale generato con i parametri attuali.")

except Exception as e:
    st.error(f"Errore durante l'elaborazione: {e}")
