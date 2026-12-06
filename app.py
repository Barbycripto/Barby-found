import json
import os
import ccxt
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import requests
from statsmodels.tsa.stattools import coint
import streamlit as st

st.set_page_config(page_title="Quant Multi-Asset & Calcio 2-1", layout="wide")

WALLET_FILE = "paper_wallet.json"

def carica_wallet():
    if os.path.exists(WALLET_FILE):
        with open(WALLET_FILE, "r") as f:
            data = json.load(f)
            data.setdefault("capitale_iniziale", 10000.0)
            data.setdefault("capitale_disponibile", 10000.0)
            data.setdefault("posizioni_aperte", [])
            data.setdefault("ordini_limite", [])
            data.setdefault("storico_operazioni", [])
            data.setdefault("btc_lotti", [])
            data.setdefault("btc_profitto_totale", 0.0)
            data.setdefault("btc_cicli_chiusi", 0)
            data.setdefault("commissioni_pagate", 0.0)
            data.setdefault("volume_totale_usd", 0.0)
            data.setdefault("log", [])
            return data
    return {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_operazioni": [],
        "btc_lotti": [],
        "btc_profitto_totale": 0.0,
        "btc_cicli_chiusi": 0,
        "commissioni_pagate": 0.0,
        "volume_totale_usd": 0.0,
        "log": []
    }

col_titolo, col_aggiorna = st.columns([5, 1])
with col_titolo:
    st.title("🎯 Quant Multi-Asset Paper Bot & Analisi Calcio 2-1")
with col_aggiorna:
    st.write("")
    if st.button("🔄 Aggiorna Live"):
        st.cache_data.clear()
        st.rerun()

wallet = carica_wallet()

tab1, tab2, tab3 = st.tabs([
    "🤖 Live Paper Bot (80 Coppie + BTC Scalper)",
    "🧪 Backtest Manuale Coppie",
    "⚽ Statistiche 2-1 + Fibonacci (Live & Storico)"
])

# ==========================================
# TAB 1: LIVE PAPER BOT
# ==========================================
with tab1:
    cap_init = wallet["capitale_iniziale"]
    cap_disp = wallet["capitale_disponibile"]
    pos_aperte = wallet["posizioni_aperte"]
    ordini_lim = wallet["ordini_limite"]
    storico = wallet["storico_operazioni"]
    btc_lotti = wallet["btc_lotti"]
    btc_prof = wallet["btc_profitto_totale"]
    btc_cicli = wallet["btc_cicli_chiusi"]
    comm_tot = wallet["commissioni_pagate"]
    vol_tot = wallet["volume_totale_usd"]

    cap_allocato = sum(p.get("allocazione", 0) for p in pos_aperte) + sum(l.get("costo_usd", 0) for l in btc_lotti)
    patrimonio_tot = cap_disp + cap_allocato
    pnl_netto = patrimonio_tot - cap_init
    pnl_pct = (pnl_netto / cap_init) * 100 if cap_init > 0 else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Patrimonio Totale", f"${patrimonio_tot:,.2f}", f"{pnl_pct:+.2f}% (${pnl_netto:+,.2f})")
    k2.metric("Liquidità Disponibile", f"${cap_disp:,.2f}")
    k3.metric("Profitto Scalping BTC", f"${btc_prof:+,.2f}", f"{btc_cicli} cicli chiusi")
    k4.metric("Commissioni / Volume", f"${comm_tot:,.2f}", f"Vol: ${vol_tot:,.0f}")

    st.divider()

    st.subheader("⚡ Scalper BTC (0.10% Take Profit)")
    if btc_lotti:
        df_btc = pd.DataFrame(btc_lotti)
        st.dataframe(df_btc, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC aperto in questo momento.")

    st.divider()

    st.subheader("📊 Grafico Spread Live (Kraken 15m)")
    col_s1, col_s2 = st.columns(2)
    sym_a_live = col_s1.selectbox("Asset A", ["SOL/USDT", "BTC/USDT", "ETH/USDT", "AVAX/USDT", "LINK/USDT", "ADA/USDT"], index=0)
    sym_b_live = col_s2.selectbox("Asset B", ["NEAR/USDT", "ETH/USDT", "SOL/USDT", "DOT/USDT", "ATOM/USDT", "XRP/USDT"], index=0)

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

    try:
        dfa, dfb = carica_candele_coppia(sym_a_live, sym_b_live)
        pa = dfa["c"].iloc[-1]
        pb = dfb["c"].iloc[-1]

        na = (dfa["c"] - dfa["c"].mean()) / (dfa["c"].std() + 1e-9)
        nb = (dfb["c"] - dfb["c"].mean()) / (dfb["c"].std() + 1e-9)
        spread = na - nb
        z_live = (spread.iloc[-1] - spread.mean()) / (spread.std() + 1e-9)
        _, p_val, _ = coint(dfa["c"], dfb["c"])

        na_o = (dfa["o"] - dfa["c"].mean()) / (dfa["c"].std() + 1e-9)
        nb_o = (dfb["o"] - dfb["c"].mean()) / (dfb["c"].std() + 1e-9)
        sp_o = na_o - nb_o

        na_h = (dfa["h"] - dfa["c"].mean()) / (dfa["c"].std() + 1e-9)
        nb_l = (dfb["l"] - dfb["c"].mean()) / (dfb["c"].std() + 1e-9)
        sp_h = np.maximum(np.maximum(sp_o, spread), na_h - nb_l)

        na_l = (dfa["l"] - dfa["c"].mean()) / (dfa["c"].std() + 1e-9)
        nb_h = (dfb["h"] - dfb["c"].mean()) / (dfb["c"].std() + 1e-9)
        sp_l = np.minimum(np.minimum(sp_o, spread), na_l - nb_h)

        m1, m2, m3 = st.columns(3)
        m1.metric(f"Prezzo {sym_a_live}", f"${pa:,.4f}")
        m2.metric(f"Prezzo {sym_b_live}", f"${pb:,.4f}")
        m3.metric("Z-Score Live", f"{z_live:+.2f}", f"p-val: {p_val:.3f}")

        fig_sp = go.Figure(data=[go.Candlestick(
            x=dfa["time"],
            open=sp_o,
            high=sp_h,
            low=sp_l,
            close=spread,
            increasing_line_color="#00CC96",
            decreasing_line_color="#EF553B"
        )])
        fig_sp.update_layout(
            title=f"Andamento a Candele dello Spread: {sym_a_live} vs {sym_b_live}",
            xaxis_rangeslider_visible=False,
            height=360,
            margin=dict(l=10, r=10, t=40, b=20)
        )
        st.plotly_chart(fig_sp, use_container_width=True)
    except Exception as e:
        st.warning(f"Caricamento grafico temporaneamente non disponibile: {e}")

    st.divider()

    c_pos, c_ord = st.columns(2)
    with c_pos:
        st.subheader("🟢 Posizioni Aperte")
        if pos_aperte:
            st.dataframe(pd.DataFrame(pos_aperte), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessuna posizione aperta al momento.")

    with c_ord:
        st.subheader("⏳ Ordini Limite in Attesa")
        if ordini_lim:
            st.dataframe(pd.DataFrame(ordini_lim), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessun ordine limite in coda.")

    st.subheader("📜 Storico Operazioni Chiuse")
    if storico:
        st.dataframe(pd.DataFrame(storico), use_container_width=True, hide_index=True)
    else:
        st.caption("Nessuna operazione ancora chiusa.")

    st.subheader("📝 Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    if log_puliti:
        for riga in log_puliti:
            st.text(riga)
    else:
        st.caption("Nessun log registrato.")

# ==========================================
# TAB 2: BACKTEST MANUALE COPPIE
# ==========================================
with tab2:
    st.subheader("🧪 Backtest Storico su Singola Coppia")
    cb1, cb2, cb3 = st.columns(3)
    bt_a = cb1.text_input("Asset A (es. GC=F, EURUSD=X)", value="GC=F")
    bt_b = cb2.text_input("Asset B (es. SI=F, GBPUSD=X)", value="SI=F")
    bt_z = cb3.slider("Soglia ingresso Z-Score", 1.0, 3.5, 2.0, 0.1)

    if st.button("Avvia Backtest"):
        try:
            df_bt = yf.download([bt_a, bt_b], period="6mo", interval="1h", progress=False)["Close"].dropna()
            if len(df_bt) < 50:
                st.error("Dati insufficienti per calcolare il backtest.")
            else:
                s1 = df_bt[bt_a]
                s2 = df_bt[bt_b]
                _, pval_bt, _ = coint(s1, s2)
                n1 = (s1 - s1.rolling(48).mean()) / (s1.rolling(48).std() + 1e-9)
                n2 = (s2 - s2.rolling(48).mean()) / (s2.rolling(48).std() + 1e-9)
                sp_bt = n1 - n2
                z_bt = (sp_bt - sp_bt.rolling(48).mean()) / (sp_bt.rolling(48).std() + 1e-9)

                trades = []
                in_pos = 0
                entry_sp = 0.0
                for i in range(48, len(z_bt)):
                    zv = z_bt.iloc[i]
                    sv = sp_bt.iloc[i]
                    if in_pos == 0:
                        if zv > bt_z:
                            in_pos = -1
                            entry_sp = sv
                        elif zv < -bt_z:
                            in_pos = 1
                            entry_sp = sv
                    elif in_pos == 1 and zv >= -0.2:
                        trades.append(sv - entry_sp)
                        in_pos = 0
                    elif in_pos == -1 and zv <= 0.2:
                        trades.append(entry_sp - sv)
                        in_pos = 0

                win_rate = (sum(1 for t in trades if t > 0) / len(trades) * 100) if trades else 0
                bm1, bm2, bm3 = st.columns(3)
                bm1.metric("P-Value Cointegrazione", f"{pval_bt:.4f}", "Cointegrata" if pval_bt < 0.05 else "Non cointegrata")
                bm2.metric("Trade Simulati (6 mesi)", f"{len(trades)}")
                bm3.metric("Win Rate", f"{win_rate:.1f}%")

                fig_bt = go.Figure()
                fig_bt.add_trace(go.Scatter(x=z_bt.index, y=z_bt, name="Z-Score", line=dict(color="#636EFA")))
                fig_bt.add_hline(y=bt_z, line_dash="dash", line_color="red")
                fig_bt.add_hline(y=-bt_z, line_dash="dash", line_color="green")
                fig_bt.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=20))
                st.plotly_chart(fig_bt, use_container_width=True)
        except Exception as e:
            st.error(f"Errore nel backtest: {e}")

# ==========================================
# TAB 3: STATISTICHE CALCIO 2-1 + FIBONACCI
# ==========================================
with tab3:
    st.subheader("⚽ Analisi Risultato Esatto 2-1 & Progressione Fibonacci")
    campionati = {
        "Serie A (Italia)": "https://www.football-data.co.uk/mmz4281/2526/I1.csv",
        "Serie B (Italia)": "https://www.football-data.co.uk/mmz4281/2526/I2.csv",
        "Premier League (Inghilterra)": "https://www.football-data.co.uk/mmz4281/2526/E0.csv",
        "La Liga (Spagna)": "https://www.football-data.co.uk/mmz4281/2526/SP1.csv",
        "Bundesliga (Germania)": "https://www.football-data.co.uk/mmz4281/2526/D1.csv",
        "Ligue 1 (Francia)": "https://www.football-data.co.uk/mmz4281/2526/F1.csv"
    }
    lega_scelta = st.selectbox("Seleziona Campionato", list(campionati.keys()))

    @st.cache_data(ttl=3600)
    def carica_dati_calcio(url):
        df = pd.read_csv(url)
        df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
        return df

    try:
        df_c = carica_dati_calcio(campionati[lega_scelta])
        squadre = sorted(list(set(df_c["HomeTeam"]).union(set(df_c["AwayTeam"]))))
        righe_stat = []
        fib_seq = [1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144]

        for sq in squadre:
            m_sq = df_c[(df_c["HomeTeam"] == sq) | (df_c["AwayTeam"] == sq)].copy()
            tot_g = len(m_sq)
            ritardo = 0
            count_21 = 0
            for _, row in m_sq.iterrows():
                is_21 = (row["FTHG"] == 2 and row["FTAG"] == 1) or (row["FTHG"] == 1 and row["FTAG"] == 2)
                if is_21:
                    count_21 += 1
                    ritardo = 0
                else:
                    ritardo += 1
            freq_pct = (count_21 / tot_g * 100) if tot_g > 0 else 0
            idx_val = round((ritardo / (tot_g / max(count_21, 1))), 2) if tot_g > 0 else 0
            step_fib = fib_seq[min(ritardo, len(fib_seq) - 1)]
            righe_stat.append({
                "Squadra": sq,
                "Partite": tot_g,
                "Esiti 2-1": count_21,
                "Freq %": round(freq_pct, 1),
                "Ritardo Attuale": ritardo,
                "Indice Urgenza": idx_val,
                "Unità Fibonacci": step_fib
            })

        df_stat = pd.DataFrame(righe_stat).sort_values(by="Indice Urgenza", ascending=False)
        st.dataframe(df_stat, use_container_width=True, hide_index=True)
    except Exception as e:
        st.warning(f"Dati campionato momentaneamente non raggiungibili: {e}")
