import json
import os
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.tsa.stattools import coint
import yfinance as yf

st.set_page_config(page_title="Quant Pairs Trading Pro", layout="wide")
st.title("📈 Quant Pairs Trading & Auto-Bot Lab")

tab_bot, tab_backtest = st.tabs(
    ["🤖 Portafoglio Bot Live (10.000$ Virtuali)", "📊 Laboratorio & Backtest"]
)

with tab_bot:
  st.subheader("🤖 Stato Portafoglio Virtuale Automatizzato (Kraken Live Data)")
  st.markdown(
      "Il bot gira ogni ora su GitHub Actions, filtra le coppie ad alti volumi"
      " (>20M$) e piazza ordini Limite nel range ±0,25%."
  )

  if os.path.exists("paper_wallet.json"):
    with open("paper_wallet.json", "r", encoding="utf-8") as f:
      wallet = json.load(f)

    saldo = wallet.get("saldo_usdt", 10000.0)
    cap_init = wallet.get("capitale_iniziale", 10000.0)
    impegnato = sum(
        p["capitale_allocato"] for p in wallet.get("posizioni_aperte", [])
    )
    patrimonio_totale = saldo + impegnato
    perf_pct = ((patrimonio_totale / cap_init) - 1) * 100

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Patrimonio Totale", f"${patrimonio_totale:,.2f}", f"{perf_pct:+.2f}%"
    )
    c2.metric("Liquidità Disponibile", f"${saldo:,.2f}")
    c3.metric("Posizioni Aperte", f"{len(wallet.get('posizioni_aperte', []))}")
    c4.metric(
        "Ordini Limite in Range",
        f"{len(wallet.get('ordini_limite_attivi', []))}",
    )

    st.caption(
        f"Ultimo controllo automatico: {wallet.get('ultimo_aggiornamento', 'Mai avviato')}"
    )

    st.markdown("### 📌 Ordini Limite in Attesa nel Range (±0,25%)")
    if wallet.get("ordini_limite_attivi"):
      st.dataframe(
          pd.DataFrame(wallet["ordini_limite_attivi"]),
          use_container_width=True,
          hide_index=True,
      )
    else:
      st.info(
          "Nessun ordine Limite in attesa nell'ora corrente (nessuna coppia ha"
          " superato lo Z-Score ±2.0 con cointegrazione valida)."
      )

    st.markdown("### 📂 Posizioni Aperte a Mercato")
    if wallet.get("posizioni_aperte"):
      st.dataframe(
          pd.DataFrame(wallet["posizioni_aperte"]),
          use_container_width=True,
          hide_index=True,
      )
    else:
      st.write("Nessuna posizione aperta al momento.")

    st.markdown("### 💰 Storico Operazioni Chiuse")
    if wallet.get("storico_operazioni"):
      st.dataframe(
          pd.DataFrame(wallet["storico_operazioni"]),
          use_container_width=True,
          hide_index=True,
      )
    else:
      st.write("Nessuna operazione ancora chiusa.")

    st.markdown("### 📝 Ultimi Log del Bot")
    for riga in wallet.get("log_esecuzioni", [])[:10]:
      st.text(riga)
  else:
    st.warning(
        "⚠️ Il file `paper_wallet.json` non è ancora stato creato. Vai su"
        " GitHub -> scheda **Actions** -> **Quant Crypto Paper Bot** -> **Run"
        " workflow** per avviare il primo ciclo!"
    )

with tab_backtest:
  st.sidebar.header("🌐 Mercato & Capitale (Backtest)")
  mercato = st.sidebar.radio(
      "Seleziona Mercato", ["Azioni USA", "Criptovalute 24/7"], index=1
  )
  capitale = st.sidebar.number_input(
      "Capitale Simulato ($)",
      min_value=100,
      max_value=1000000,
      value=1000,
      step=100,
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
    default_comm = 0.25
  else:
    ticker1 = st.sidebar.text_input("Azione A (es. KO, XOM, V)", "XOM").upper()
    ticker2 = st.sidebar.text_input(
        "Azione B (es. PEP, CVX, MA)", "CVX"
    ).upper()
    giorni_anno = 252
    default_z_in = 1.5
    default_comm = 0.05

  periodo = st.sidebar.selectbox(
      "Periodo storico", ["6mo", "1y", "2y", "5y"], index=1
  )
  finestra = st.sidebar.slider("Finestra Mobile (giorni)", 10, 100, 30)
  soglia_ingresso = st.sidebar.slider(
      "Soglia Ingresso (Z-Score)", 1.0, 3.0, default_z_in, 0.1
  )
  soglia_uscita = st.sidebar.slider(
      "Soglia Uscita (Z-Score)", 0.0, 1.0, 0.2, 0.1
  )
  stop_loss_z = st.sidebar.slider("Stop-Loss (Z-Score)", 2.5, 5.0, 3.5, 0.1)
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
      st.error("Impossibile trovare dati validi per i ticker inseriti.")
    else:
      _, p_value, _ = coint(df[ticker1], df[ticker2])
      if p_value < 0.05:
        st.success(
            f"✅ **COPPIA VALIDATA (p-value = {p_value:.4f} < 0.05):**"
            " Cointegrazione confermata."
        )
      else:
        st.warning(
            f"⚠️ **ATTENZIONE (p-value = {p_value:.4f} ≥ 0.05):** Coppia non"
            " cointegrata nel periodo scelto."
        )

      df["Norm_A"] = (df[ticker1] / df[ticker1].iloc[0]) * 100
      df["Norm_B"] = (df[ticker2] / df[ticker2].iloc[0]) * 100
      df["Spread"] = df["Norm_A"] - df["Norm_B"]
      df["Media"] = df["Spread"].rolling(window=finestra).mean()
      df["Std"] = df["Spread"].rolling(window=finestra).std()
      df["Z_Score"] = (df["Spread"] - df["Media"]) / df["Std"]

      posizione = 0
      posizioni = []
      for _, row in df.iterrows():
        z = row["Z_Score"]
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
        elif (posizione == -1 and z <= soglia_uscita) or (
            posizione == 1 and z >= -soglia_uscita
        ):
          posizione = 0
        posizioni.append(posizione)

      df["Posizione"] = posizioni
      ret_A = df[ticker1].pct_change()
      ret_B = df[ticker2].pct_change()
      trades = df["Posizione"].diff().abs().fillna(0)
      df["Rendimento_Strategia"] = (
          df["Posizione"].shift(1) * (ret_A - ret_B)
      ) - (trades * commissione)
      df["Rendimento_Strategia"] = df["Rendimento_Strategia"].fillna(0)
      df["Equity_Curve"] = (1 + df["Rendimento_Strategia"]).cumprod() * capitale

      rendimento_totale = ((df["Equity_Curve"].iloc[-1] / capitale) - 1) * 100
      sharpe = (
          (
              df["Rendimento_Strategia"].mean()
              / df["Rendimento_Strategia"].std()
          )
          * np.sqrt(giorni_anno)
          if df["Rendimento_Strategia"].std() != 0
          else 0
      )
      rolling_max = df["Equity_Curve"].cummax()
      max_dd = (((df["Equity_Curve"] - rolling_max) / rolling_max).min()) * 100

      m1, m2, m3, m4 = st.columns(4)
      m1.metric(
          "Capitale Finale",
          f"${df['Equity_Curve'].iloc[-1]:.2f}",
          f"{rendimento_totale:.2f}%",
      )
      m2.metric("Sharpe Ratio", f"{sharpe:.2f}")
      m3.metric("Max Drawdown", f"{max_dd:.2f}%")
      m4.metric("Operazioni", f"{int(trades.sum() / 2)}")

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
  except Exception as e:
    st.error(f"Errore durante l'elaborazione: {e}")
