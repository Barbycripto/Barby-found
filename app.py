import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

# Configurazione pagina
st.set_page_config(page_title="Quant Pairs Trading Lab", layout="wide")
st.title("Quant Pairs Trading Backtester")
st.markdown(
    "Simulatore interattivo di arbitraggio statistico su dati reali di mercato."
)

# Sidebar per i parametri
st.sidebar.header("Parametri Strategia")
ticker1 = st.sidebar.text_input("Ticker Azione A (es. KO, XOM, MSFT)", "KO").upper()
ticker2 = st.sidebar.text_input("Ticker Azione B (es. PEP, CVX, AAPL)", "PEP").upper()
periodo = st.sidebar.selectbox(
    "Periodo storico", ["1y", "2y", "5y", "10y"], index=1
)

st.sidebar.subheader("Parametri Statistici")
finestra = st.sidebar.slider("Finestra Mobile (giorni)", 10, 100, 30)
soglia_ingresso = st.sidebar.slider(
    "Soglia Ingresso (Z-Score)", 1.0, 3.0, 1.5, 0.1
)
soglia_uscita = st.sidebar.slider(
    "Soglia Uscita (Z-Score)", 0.0, 1.0, 0.2, 0.1
)
commissione = st.sidebar.number_input(
    "Commissione per trade (%)", 0.0, 1.0, 0.05, 0.01
) / 100


# Scaricamento dati con caching
@st.cache_data
def scarica_dati(t1, t2, per):
  dati = yf.download([t1, t2], period=per, progress=False)["Close"]
  return dati.dropna()


try:
  df = scarica_dati(ticker1, ticker2, periodo)

  if df.empty or len(df.columns) < 2:
    st.error("Impossibile trovare dati validi per i ticker inseriti.")
  else:
    # Normalizzazione dei prezzi (base 100) per confronto visivo
    df["Norm_A"] = (df[ticker1] / df[ticker1].iloc[0]) * 100
    df["Norm_B"] = (df[ticker2] / df[ticker2].iloc[0]) * 100

    # Calcolo Spread e Z-Score sui prezzi normalizzati
    df["Spread"] = df["Norm_A"] - df["Norm_B"]
    df["Media"] = df["Spread"].rolling(window=finestra).mean()
    df["Std"] = df["Spread"].rolling(window=finestra).std()
    df["Z_Score"] = (df["Spread"] - df["Media"]) / df["Std"]

    # Logica segnali
    posizione = 0
    posizioni = []
    for z in df["Z_Score"]:
      if pd.isna(z):
        posizioni.append(0)
        continue
      if z > soglia_ingresso:
        posizione = -1  # Short A, Long B
      elif z < -soglia_ingresso:
        posizione = 1  # Long A, Short B
      elif abs(z) < soglia_uscita:
        posizione = 0  # Chiudi
      posizioni.append(posizione)

    df["Posizione"] = posizioni

    # Calcolo rendimenti percentuali giornalieri
    ret_A = df[ticker1].pct_change()
    ret_B = df[ticker2].pct_change()

    # Rendimento strategia: posizione * (ret_A - ret_B) - costi di transazione
    trades = df["Posizione"].diff().abs().fillna(0)
    df["Rendimento_Strategia"] = (
        df["Posizione"].shift(1) * (ret_A - ret_B)
    ) - (trades * commissione)
    df["Rendimento_Strategia"] = df["Rendimento_Strategia"].fillna(0)
    df["Equity_Curve"] = (1 + df["Rendimento_Strategia"]).cumprod() * 100

    # Calcolo Metriche
    rendimento_totale = (df["Equity_Curve"].iloc[-1] - 100)
    sharpe_ratio = (
        (
            df["Rendimento_Strategia"].mean()
            / df["Rendimento_Strategia"].std()
        )
        * np.sqrt(252)
        if df["Rendimento_Strategia"].std() != 0
        else 0
    )
    rolling_max = df["Equity_Curve"].cummax()
    drawdown = (df["Equity_Curve"] - rolling_max) / rolling_max
    max_drawdown = drawdown.min() * 100
    num_operazioni = int(trades.sum() / 2)

    # Dashboard Metriche
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Rendimento Totale", f"{rendimento_totale:.2f}%")
    col2.metric("Sharpe Ratio (Annualizzato)", f"{sharpe_ratio:.2f}")
    col3.metric("Max Drawdown", f"{max_drawdown:.2f}%")
    col4.metric("Cicli Completati", f"{num_operazioni}")

    # Grafico 1: Equity Curve
    st.subheader("Curva dei Profitti (Capitale iniziale = 100)")
    fig_eq = go.Figure()
    fig_eq.add_trace(
        go.Scatter(
            x=df.index,
            y=df["Equity_Curve"],
            mode="lines",
            name="Strategia",
            line=dict(color="#00CC96", width=2),
        )
    )
    fig_eq.update_layout(height=350, margin=dict(l=20, r=20, t=30, b=20))
    st.plotly_chart(fig_eq, use_container_width=True)

    # Grafico 2: Z-Score e Soglie
    st.subheader("Andamento Z-Score e Segnali")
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
    fig_z.add_hline(
        y=soglia_ingresso, line_dash="dash", line_color="red", annotation_text="Short Spread"
    )
    fig_z.add_hline(
        y=-soglia_ingresso, line_dash="dash", line_color="green", annotation_text="Long Spread"
    )
    fig_z.add_hline(y=0, line_color="gray", line_width=1)
    fig_z.update_layout(height=300, margin=dict(l=20, r=20, t=30, b=20))
    st.plotly_chart(fig_z, use_container_width=True)

except Exception as e:
  st.error(f"Errore durante l'elaborazione: {e}")
