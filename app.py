import json
import os
import ccxt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.tsa.stattools import coint
import yfinance as yf

st.set_page_config(page_title="BarbyFound Quant Lab", layout="wide", initial_sidebar_state="collapsed")
st.title("📈 BarbyFound Quant & Auto-Bot Lab")

tab1, tab2 = st.tabs([
    "🤖 Portafoglio Live & BTC 1000",
    "📊 Laboratorio & Backtest",
])

def calcola_info_vip(vol):
    if vol >= 5_000_000:
        return "Istituzionale ECN", "0.0025%", 5_000_000, 1.0
    elif vol >= 1_000_000:
        return "VIP 3", "0.010%", 5_000_000, vol / 5_000_000
    elif vol >= 250_000:
        return "VIP 2", "0.030%", 1_000_000, vol / 1_000_000
    elif vol >= 50_000:
        return "VIP 1", "0.060%", 250_000, vol / 250_000
    else:
        return "Base", "0.100%", 50_000, vol / 50_000

# ==========================================
# SCHEDA 1: PORTAFOGLIO BOT LIVE + BTC SCALPER
# ==========================================
with tab1:
    col_top1, col_top2 = st.columns([3, 1])
    with col_top1:
        st.caption("80 Coppie (Crypto/Forex/Commodities) + Scalper BTC 1.000 Ops (+0,10%)")
    with col_top2:
        if st.button("🔄 Aggiorna Live", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    wallet_path = "paper_wallet.json"
    if os.path.exists(wallet_path):
        with open(wallet_path, "r") as f:
            wallet = json.load(f)

        cap_init = wallet.get("capitale_iniziale", 10000.0)
        liq = wallet.get("liquidita", 10000.0)
        vol_tot = wallet.get("volume_scambiato_usd", 0.0)
        aperte = wallet.get("posizioni_aperte", [])
        pendenti = wallet.get("ordini_pendenti", [])
        chiusi = wallet.get("storico_chiusi", [])
        btc_lotti = wallet.get("btc_lotti_aperti", [])
        btc_ops = wallet.get("btc_ops_completate", 0)
        btc_pnl = wallet.get("btc_pnl_totale", 0.0)
        logs = wallet.get("log", [])
        ultimo_agg = wallet.get("ultimo_aggiornamento", "N/D")

        valore_aperte = sum(p.get("valore_usd", 0) * 2 for p in aperte) + sum(l.get("valore_usd", 0) for l in btc_lotti)
        patrimonio_tot = liq + valore_aperte
        var_pct = ((patrimonio_tot / cap_init) - 1) * 100

        num_chiusi = len(chiusi)
        if num_chiusi > 0:
            pnl_list = [c.get("PnL Netto ($)", 0) for c in chiusi]
            vincite = [x for x in pnl_list if x > 0]
            perdite = [abs(x) for x in pnl_list if x < 0]
            win_rate = (len(vincite) / num_chiusi) * 100
            ev_usd = np.mean(pnl_list)
        else:
            win_rate = 0.0
            ev_usd = 0.0

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Patrimonio Totale", f"${patrimonio_tot:,.2f}", f"{var_pct:+.2f}%")
        c2.metric("Liquidità Libera", f"${liq:,.2f}")
        c3.metric("Win Rate (%)", f"{win_rate:.1f}%", f"{num_chiusi} ops")
        c4.metric("Valore Atteso (EV)", f"${ev_usd:+.2f}")

        # Barra Scalata VIP
        nome_vip, comm_str, target_vip, prog_vip = calcola_info_vip(vol_tot)
        st.caption(f"⏱️ Aggiornato: **{ultimo_agg}** | 🏆 Livello: **{nome_vip}** (Comm: **{comm_str}**) | Volume: **${vol_tot:,.0f}** / ${target_vip:,.0f}")
        st.progress(min(prog_vip, 1.0))

        # PANNELLO DEDICATO SCALPER BTC 1.000 OPERAZIONI (+0,10%)
        st.markdown("---")
        st.subheader("⚡ Scalper BTC Live (Obiettivo 1.000 Operazioni a +0,10%)")
        b1, b2, b3 = st.columns(3)
        b1.metric("Cicli BTC Completati", f"{btc_ops} / 1.000")
        b2.metric("Lotti BTC Attivi", f"{len(btc_lotti)} / 8")
        b3.metric("PnL Netto Scalper BTC", f"${btc_pnl:+.2f}")
        st.progress(min(btc_ops / 1000.0, 1.0))

        if btc_lotti:
            st.dataframe(pd.DataFrame(btc_lotti), use_container_width=True, hide_index=True)
        else:
            st.info("Nessun lotto BTC aperto: al prossimo ciclo il bot acquisterà il primo lotto al prezzo reale.")

        # MONITORAGGIO TEMPO REALE DELLE COPPIE
        st.markdown("---")
        st.subheader("📡 Monitoraggio Tempo Reale Coppie (Candele 15m)")

        coppie_live = [
            ("BTC/USDT", "ETH/USDT"),
            ("ETH/USDT", "SOL/USDT"),
            ("SOL/USDT", "AVAX/USDT"),
            ("SOL/USDT", "NEAR/USDT"),
            ("LINK/USDT", "DOT/USDT"),
            ("ADA/USDT", "XRP/USDT"),
            ("RENDER/USDT", "FET/USDT"),
            ("ARB/USDT", "OP/USDT"),
        ]
        nomi_coppie = [f"{a} vs {b}" for a, b in coppie_live]
        scelta = st.selectbox("Seleziona Coppia Live da osservare:", nomi_coppie, index=0)
        sym_a, sym_b = scelta.split(" vs ")

        @st.cache_data(ttl=120)
        def scarica_coppia_live(sa, sb):
            ex = ccxt.bybit({"enableRateLimit": True})
            ra = ex.fetch_ohlcv(sa, timeframe="15m", limit=60)
            rb = ex.fetch_ohlcv(sb, timeframe="15m", limit=60)
            dfa = pd.DataFrame(ra, columns=["ts", "o", "h", "l", "c", "v"])
            dfb = pd.DataFrame(rb, columns=["ts", "o", "h", "l", "c", "v"])
            dfa["time"] = pd.to_datetime(dfa["ts"], unit="ms")
            dfb["time"] = pd.to_datetime(dfb["ts"], unit="ms")
            return dfa, dfb

        try:
            dfa, dfb = scarica_coppia_live(sym_a, sym_b)
            na_o = (dfa["o"] / dfa["c"].iloc[0]) * 100
            na_h = (dfa["h"] / dfa["c"].iloc[0]) * 100
            na_l = (dfa["l"] / dfa["c"].iloc[0]) * 100
            na_c = (dfa["c"] / dfa["c"].iloc[0]) * 100

            nb_o = (dfb["o"] / dfb["c"].iloc[0]) * 100
            nb_h = (dfb["h"] / dfb["c"].iloc[0]) * 100
            nb_l = (dfb["l"] / dfb["c"].iloc[0]) * 100
            nb_c = (dfb["c"] / dfb["c"].iloc[0]) * 100

            sp_o = na_o - nb_o
            sp_c = na_c - nb_c
            sp_h = np.maximum(sp_o, sp_c) + abs(na_h - na_l) * 0.25
            sp_l = np.minimum(sp_o, sp_c) - abs(nb_h - nb_l) * 0.25

            media_sp = sp_c.rolling(48).mean()
            std_sp = sp_c.rolling(48).std()
            z_live = float((sp_c.iloc[-1] - media_sp.iloc[-1]) / std_sp.iloc[-1])
            _, p_live, _ = coint(dfa["c"], dfb["c"])

            m1, m2, m3, m4 = st.columns(4)
            m1.metric(sym_a.split("/")[0], f"${dfa['c'].iloc[-1]:,.3f}")
            m2.metric(sym_b.split("/")[0], f"${dfb['c'].iloc[-1]:,.3f}")
            m3.metric("Z-Score Live", f"{z_live:+.2f}")
            m4.metric("Cointegrazione (p)", f"{p_live:.3f}")

            fig_candle = go.Figure()
            fig_candle.add_trace(go.Candlestick(
                x=dfa["time"], open=sp_o, high=sp_h, low=sp_l, close=sp_c, name="Spread (15m)"
            ))
            fig_candle.add_trace(go.Scatter(
                x=dfa["time"], y=media_sp + 1.75 * std_sp, mode="lines",
                line=dict(color="red", dash="dash", width=1), name="Soglia Short (+1.75)"
            ))
            fig_candle.add_trace(go.Scatter(
                x=dfa["time"], y=media_sp - 1.75 * std_sp, mode="lines",
                line=dict(color="green", dash="dash", width=1), name="Soglia Long (-1.75)"
            ))
            fig_candle.update_layout(
                title=f"Candele Spread Live: {scelta} (15m)",
                height=320,
                xaxis_rangeslider_visible=False,
                margin=dict(l=5, r=5, t=35, b=10)
            )
            st.plotly_chart(fig_candle, use_container_width=True)
        except Exception as e:
            st.warning(f"Caricamento grafico live in corso: {e}")

        # Curva del Patrimonio
        st.markdown("---")
        st.subheader("📈 Curva del Patrimonio ($)")
        if num_chiusi > 0:
            df_chiusi = pd.DataFrame(chiusi).iloc[::-1].reset_index(drop=True)
            df_chiusi["Capitale Cumulato"] = cap_init + df_chiusi["PnL Netto ($)"].cumsum()
            df_chiusi["Op #"] = df_chiusi.index + 1

            fig_eq = go.Figure()
            fig_eq.add_trace(go.Scatter(
                x=df_chiusi["Op #"], y=df_chiusi["Capitale Cumulato"],
                mode="lines+markers", line=dict(color="#00CC96", width=3)
            ))
            fig_eq.add_hline(y=cap_init, line_dash="dash", line_color="gray")
            fig_eq.update_layout(height=250, margin=dict(l=5, r=5, t=20, b=10))
            st.plotly_chart(fig_eq, use_container_width=True)
        else:
            st.info("La curva del patrimonio si popolerà automaticamente alla chiusura del primo ciclo.")

        # Tabelle riepilogative
        st.subheader("📂 Posizioni Pairs Trading Aperte")
        if aperte:
            st.dataframe(pd.DataFrame(aperte), use_container_width=True, hide_index=True)
        else:
            st.write("Nessuna coppia aperta al momento.")

        st.subheader("💰 Ultimi 20 Cicli Chiusi")
        if chiusi:
            st.dataframe(pd.DataFrame(chiusi).head(20), use_container_width=True, hide_index=True)
        else:
            st.write("Nessuna operazione ancora chiusa.")

        st.subheader("📝 Log di Sistema")
        for riga in logs[:15]:
            st.text(riga)
    else:
        st.warning("Portafoglio non ancora inizializzato. Avvia il workflow su GitHub Actions.")

# ==========================================
# SCHEDA 2: LABORATORIO MANUALE (TENDINA)
# ==========================================
with tab2:
    with st.expander("⚙️ Apri / Chiudi Parametri di Simulazione", expanded=False):
        mercato = st.radio("Mercato", ["Criptovalute 24/7", "Azioni USA"], index=0)
        capitale = st.number_input("Capitale ($)", 100, 1000000, 1000, 100)
        if mercato == "Criptovalute 24/7":
            ticker1 = st.text_input("Crypto A", "ETH-USD").upper()
            ticker2 = st.text_input("Crypto B", "SOL-USD").upper()
        else:
            ticker1 = st.text_input("Azione A", "XOM").upper()
            ticker2 = st.text_input("Azione B", "CVX").upper()
        periodo = st.selectbox("Periodo", ["6mo", "1y", "2y", "5y"], index=1)
        finestra = st.slider("Finestra Mobile", 10, 100, 30)
        soglia_in = st.slider("Soglia Ingresso Z", 1.0, 3.0, 1.75, 0.1)

    @st.cache_data(ttl=3600)
    def scarica_storico(t1, t2, per):
        return yf.download([t1, t2], period=per, progress=False)["Close"].dropna()

    try:
        df = scarica_storico(ticker1, ticker2, periodo)
        if not df.empty and len(df.columns) >= 2:
            _, p_val, _ = coint(df[ticker1], df[ticker2])
            st.write(f"**p-value Cointegrazione:** `{p_val:.4f}`")
            norm_a = (df[ticker1] / df[ticker1].iloc[0]) * 100
            norm_b = (df[ticker2] / df[ticker2].iloc[0]) * 100
            spread = norm_a - norm_b
            z_s = (spread - spread.rolling(finestra).mean()) / spread.rolling(finestra).std()

            fig_z = go.Figure()
            fig_z.add_trace(go.Scatter(x=df.index, y=z_s, mode="lines", name="Z-Score"))
            fig_z.add_hline(y=soglia_in, line_dash="dash", line_color="red")
            fig_z.add_hline(y=-soglia_in, line_dash="dash", line_color="green")
            fig_z.update_layout(height=300, margin=dict(l=5, r=5, t=20, b=10))
            st.plotly_chart(fig_z, use_container_width=True)
    except Exception as e:
        st.error(f"Errore: {e}")
