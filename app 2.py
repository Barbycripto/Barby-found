import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from statsmodels.tsa.stattools import coint

# Configurazione pagina
st.set_page_config(page_title="Quant Pairs Trading Lab", layout="wide")
st.title("📈 Quant Pairs Trading & Segnali")
st.markdown("Analisi statistica di cointegrazione, backtesting e segnali operativi su dati reali.")

# Sidebar per i parametri
st.sidebar.header("⚙️ Parametri Strategia")
ticker1 = st.sidebar.text_input("Ticker Azione A (es. XOM, V, KO)", "XOM").upper().strip()
ticker2 = st.sidebar.text_input("Ticker Azione B (es. CVX, MA, PEP)", "CVX").upper().strip()
periodo = st.sidebar.selectbox("Periodo storico", ["1y", "2y", "5y", "10y"], index=1)

st.sidebar.subheader("Parametri Statistici & Rischio")
finestra = st.sidebar.slider("Finestra Mobile (giorni)", 10, 100, 30)
soglia_ingresso = st.sidebar.slider("Soglia Ingresso (Z-Score)", 1.0, 3.0, 2.0, 0.1)
soglia_uscita = st.sidebar.slider("Soglia Uscita (Z-Score)", 0.0, 1.0, 0.2, 0.1)
soglia_stoploss = st.sidebar.slider("Soglia Stop-Loss (Z-Score)", 2.5, 5.0, 3.5, 0.1)
commissione = st.sidebar.number_input("Commissione per trade (%)", 0.0, 1.0, 0.05, 0.01) / 100

@st.cache_data(ttl=3600)
def scarica_dati(t1, t2, per):
    dati = yf.download([t1, t2], period=per, progress=False)["Close"]
    if isinstance(dati.columns, pd.MultiIndex):
        dati.columns = dati.columns.get_level_values(0)
    return dati.dropna()

try:
    df = scarica_dati(ticker1, ticker2, periodo)

    if df.empty or len(df.columns) < 2 or ticker1 not in df.columns or ticker2 not in df.columns:
        st.error("Impossibile trovare dati validi per i ticker inseriti. Controlla i simboli su Yahoo Finance.")
    else:
        # 1. Test Statistico di Cointegrazione (Engle-Granger)
        score, pvalue, _ = coint(df[ticker1], df[ticker2])
        
        st.subheader("🔬 1. Verifica Matematica della Coppia (Cointegrazione)")
        if pvalue < 0.05:
            st.success(f"**Coppia Cointegrata (p-value = {pvalue:.4f} < 0.05):** Esiste un legame statistico solido. I due titoli tendono a riallinearsi nel tempo.")
        else:
            st.warning(f"**Coppia NON Cointegrata (p-value = {pvalue:.4f} ≥ 0.05):** Rischio elevato. I due titoli potrebbero divergere senza tornare alla media.")

        # 2. Normalizzazione e Calcolo Z-Score
        df["Norm_A"] = (df[ticker1] / df[ticker1].iloc[0]) * 100
        df["Norm_B"] = (df[ticker2] / df[ticker2].iloc[0]) * 100
        df["Spread"] = df["Norm_A"] - df["Norm_B"]
        df["Media"] = df["Spread"].rolling(window=finestra).mean()
        df["Std"] = df["Spread"].rolling(window=finestra).std()
        df["Z_Score"] = (df["Spread"] - df["Media"]) / df["Std"]

        # 3. Logica Segnali con Stop-Loss Statistico
        posizione = 0
        posizioni = []
        azioni_log = []

        for idx, row in df.iterrows():
            z = row["Z_Score"]
            if pd.isna(z):
                posizioni.append(0)
                azioni_log.append("Attesa dati")
                continue

            nuova_pos = posizione
            evento = ""

            if posizione == 0:
                if soglia_ingresso < z < soglia_stoploss:
                    nuova_pos = -1
                    evento = f"VENDI {ticker1} / COMPRA {ticker2}"
                elif -soglia_stoploss < z < -soglia_ingresso:
                    nuova_pos = 1
                    evento = f"COMPRA {ticker1} / VENDI {ticker2}"
            elif posizione == -1:
                if z >= soglia_stoploss:
                    nuova_pos = 0
                    evento = "STOP-LOSS (Divergenza eccessiva)"
                elif z <= soglia_uscita:
                    nuova_pos = 0
                    evento = "CHIUDI POSIZIONI (Take Profit)"
            elif posizione == 1:
                if z <= -soglia_stoploss:
                    nuova_pos = 0
                    evento = "STOP-LOSS (Divergenza eccessiva)"
                elif z >= -soglia_uscita:
                    nuova_pos = 0
                    evento = "CHIUDI POSIZIONI (Take Profit)"

            posizione = nuova_pos
            posizioni.append(posizione)
            azioni_log.append(evento)

        df["Posizione"] = posizioni
        df["Evento"] = azioni_log

        # 4. Stato Operativo Attuale (Oggi)
        ultimo_z = df["Z_Score"].iloc[-1]
        ultima_pos = df["Posizione"].iloc[-1]
        prezzo_a = df[ticker1].iloc[-1]
        prezzo_b = df[ticker2].iloc[-1]
        ultima_data = df.index[-1].strftime("%d/%m/%Y")

        st.subheader(f"🚦 2. Stato Segnale Attuale (Aggiornato al {ultima_data})")
        c1, c2, c3 = st.columns(3)
        c1.metric(f"Prezzo {ticker1}", f"${prezzo_a:.2f}")
        c2.metric(f"Prezzo {ticker2}", f"${prezzo_b:.2f}")
        c3.metric("Z-Score Attuale", f"{ultimo_z:.2f}")

        if ultima_pos == 1:
            st.info(f"🟢 **SEGNALE ATTIVO — LONG SPREAD:** Modello posizionato in **ACQUISTO su {ticker1}** e **VENDITA (Short) su {ticker2}**. Obiettivo: chiusura quando Z-Score torna verso { -soglia_uscita }.")
        elif ultima_pos == -1:
            st.info(f"🔴 **SEGNALE ATTIVO — SHORT SPREAD:** Modello posizionato in **VENDITA (Short) su {ticker1}** e **ACQUISTO su {ticker2}**. Obiettivo: chiusura quando Z-Score torna verso { soglia_uscita }.")
        else:
            st.secondary_badge if hasattr(st, "secondary_badge") else None
            st.write(f"⚪ **STATO NEUTRO (ATTENDI):** Nessuna posizione aperta. Il modello attende che lo Z-Score superi **+{soglia_ingresso}** o scenda sotto **-{soglia_ingresso}**.")

        # 5. Calcolo Rendimenti Backtest
        ret_A = df[ticker1].pct_change()
        ret_B = df[ticker2].pct_change()
        trades = df["Posizione"].diff().abs().fillna(0)
        df["Rendimento_Strategia"] = (df["Posizione"].shift(1) * (ret_A - ret_B)) - (trades * commissione)
        df["Rendimento_Strategia"] = df["Rendimento_Strategia"].fillna(0)
        df["Equity_Curve"] = (1 + df["Rendimento_Strategia"]).cumprod() * 100

        rendimento_totale = df["Equity_Curve"].iloc[-1] - 100
        sharpe_ratio = (df["Rendimento_Strategia"].mean() / df["Rendimento_Strategia"].std()) * np.sqrt(252) if df["Rendimento_Strategia"].std() != 0 else 0
        rolling_max = df["Equity_Curve"].cummax()
        max_drawdown = ((df["Equity_Curve"] - rolling_max) / rolling_max).min() * 100
        num_operazioni = int(trades.sum() / 2)

        st.subheader("📊 3. Performance Storica Simulata")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Rendimento Totale", f"{rendimento_totale:.2f}%")
        col2.metric("Sharpe Ratio", f"{sharpe_ratio:.2f}")
        col3.metric("Max Drawdown", f"{max_drawdown:.2f}%")
        col4.metric("Cicli Completati", f"{num_operazioni}")

        fig_eq = go.Figure()
        fig_eq.add_trace(go.Scatter(x=df.index, y=df["Equity_Curve"], mode="lines", name="Capitale", line=dict(color="#00CC96", width=2)))
        fig_eq.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=10), title="Curva dei Profitti (Base 100)")
        st.plotly_chart(fig_eq, use_container_width=True)

        # 6. Grafico Z-Score con Soglie e Stop-Loss
        fig_z = go.Figure()
        fig_z.add_trace(go.Scatter(x=df.index, y=df["Z_Score"], mode="lines", name="Z-Score", line=dict(color="#636EFA")))
        fig_z.add_hline(y=soglia_ingresso, line_dash="dash", line_color="orange", annotation_text="Vendi A / Compra B")
        fig_z.add_hline(y=-soglia_ingresso, line_dash="dash", line_color="green", annotation_text="Compra A / Vendi B")
        fig_z.add_hline(y=soglia_stoploss, line_dash="dot", line_color="red", annotation_text="Stop-Loss")
        fig_z.add_hline(y=-soglia_stoploss, line_dash="dot", line_color="red", annotation_text="Stop-Loss")
        fig_z.add_hline(y=0, line_color="gray", line_width=1)
        fig_z.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=10), title="Andamento Z-Score e Livelli Operativi")
        st.plotly_chart(fig_z, use_container_width=True)

        # 7. Tabella Storico Segnali Generati
        st.subheader("📋 4. Ultimi Segnali Generati dal Modello")
        storico_segnali = df[df["Evento"] != ""][[ticker1, ticker2, "Z_Score", "Evento"]].tail(15).iloc[::-1]
        if not storico_segnali.empty:
            storico_segnali.index = storico_segnali.index.strftime("%d/%m/%Y")
            storico_segnali["Z_Score"] = storico_segnali["Z_Score"].round(2)
            storico_segnali[ticker1] = storico_segnali[ticker1].round(2)
            storico_segnali[ticker2] = storico_segnali[ticker2].round(2)
            st.dataframe(storico_segnali, use_container_width=True)
        else:
            st.info("Nessun segnale generato nel periodo selezionato con queste soglie.")

        st.caption("⚠️ Nota: Strumento a scopo esclusivamente educativo e di analisi statistica. Non costituisce consulenza finanziaria.")

except Exception as e:
    st.error(f"Errore durante l'elaborazione: {e}")
