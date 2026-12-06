import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import ccxt
import plotly.graph_objects as go
import json
import os
import base64
import requests
from datetime import datetime, date, timedelta
from statsmodels.tsa.stattools import coint

st.set_page_config(page_title="BarbyFound Quant & Auto-Bot Lab", page_icon="📈", layout="wide")

WALLET_FILE = "paper_wallet.json"

def carica_wallet():
    if os.path.exists(WALLET_FILE):
        try:
            with open(WALLET_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                data.setdefault("capitale_disponibile", 10000.0)
                data.setdefault("profit_vault", 0.0)
                data.setdefault("btc_lotti", [])
                data.setdefault("btc_profitto_totale", 0.0)
                data.setdefault("posizioni_aperte", [])
                data.setdefault("ordini_limite", [])
                data.setdefault("storico_operazioni", [])
                data.setdefault("storico_equity", [])
                data.setdefault("coppie_custom", [])
                data.setdefault("log", [])
                return data
        except Exception:
            pass
    return {
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "btc_lotti": [],
        "btc_profitto_totale": 0.0,
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_operazioni": [],
        "storico_equity": [],
        "coppie_custom": [],
        "log": []
    }

def salva_coppia_su_github(sym_a, sym_b, soglia_z, p_val, win_rate):
    token = st.secrets.get("GITHUB_TOKEN", "") if hasattr(st, "secrets") else ""
    repo = st.secrets.get("GITHUB_REPO", "Barbycripto/Barby-found") if hasattr(st, "secrets") else "Barbycripto/Barby-found"
    if not token:
        return False, "GITHUB_TOKEN non configurato nei Secrets di Streamlit."

    url = f"https://api.github.com/repos/{repo}/contents/{WALLET_FILE}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code != 200:
            return False, f"Errore lettura GitHub ({r.status_code})"
        res_json = r.json()
        sha = res_json["sha"]
        contenuto = json.loads(base64.b64decode(res_json["content"]).decode("utf-8"))

        custom_list = contenuto.setdefault("coppie_custom", [])
        esiste = False
        for item in custom_list:
            if item.get("sym_a") == sym_a and item.get("sym_b") == sym_b:
                item["soglia_z"] = round(float(soglia_z), 2)
                item["p_val"] = round(float(p_val), 4)
                item["win_rate"] = round(float(win_rate), 1)
                esiste = True
                break
        if not esiste:
            custom_list.append({
                "sym_a": sym_a,
                "sym_b": sym_b,
                "soglia_z": round(float(soglia_z), 2),
                "p_val": round(float(p_val), 4),
                "win_rate": round(float(win_rate), 1)
            })

        nuovo_b64 = base64.b64encode(json.dumps(contenuto, indent=2).encode("utf-8")).decode("utf-8")
        put_data = {
            "message": f"Auto-attivazione coppia positiva {sym_a}/{sym_b}",
            "content": nuovo_b64,
            "sha": sha
        }
        r_put = requests.put(url, headers=headers, json=put_data, timeout=10)
        if r_put.status_code in [200, 201]:
            disp_url = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
            requests.post(disp_url, headers=headers, json={"ref": "main"}, timeout=8)
            return True, f"Coppia {sym_a}/{sym_b} salvata su GitHub e bot avviato!"
        return False, f"Errore salvataggio GitHub ({r_put.status_code})"
    except Exception as e:
        return False, str(e)

col_title, col_btn = st.columns([5, 1])
with col_title:
    st.title("📈 BarbyFound Quant & Auto-Bot Lab")
with col_btn:
    st.write("")
    if st.button("🔄 Aggiorna Live"):
        st.cache_data.clear()
        st.rerun()

wallet = carica_wallet()

tab1, tab2, tab3 = st.tabs([
    "📡 Portafoglio Bot Live",
    "🧪 Laboratorio & Backtest",
    "⚽ Analisi Storica & Fibonacci"
])

# ==============================================================================
# TAB 1: PORTAFOGLIO BOT LIVE
# ==============================================================================
with tab1:
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    profit_vault = float(wallet.get("profit_vault", 0.0))
    btc_lotti = wallet.get("btc_lotti", [])
    pos_aperte = wallet.get("posizioni_aperte", [])
    ord_limite = wallet.get("ordini_limite", [])

    val_btc_impegnato = sum(float(l.get("costo_usd", 0)) for l in btc_lotti)
    val_coppie_impegnato = sum(float(p.get("allocazione", 0)) for p in pos_aperte)
    capitale_operativo_tot = cap_disp + val_btc_impegnato + val_coppie_impegnato

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💼 Capitale Operativo", f"${capitale_operativo_tot:,.2f}", f"Disp: ${cap_disp:,.2f}")
    k2.metric("🏦 Cassaforte Profitti (Isolati)", f"${profit_vault:,.2f}", "100% Utili Protetti")
    k3.metric("₿ Profitto Scalper BTC", f"${float(wallet.get('btc_profitto_totale', 0.0)):,.2f}", f"{len(btc_lotti)} lotti attivi")
    k4.metric("📊 Posizioni Coppie", f"{len(pos_aperte)} aperte", f"{len(ord_limite)} ordini limite")

    st.divider()

    # Strategia continua BTC (+1.000)
    st.subheader("₿ Strategia Continua BTC (+1.000 Vendita & Riacquisto)")
    if btc_lotti:
        df_btc = pd.DataFrame(btc_lotti)
        st.dataframe(df_btc, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC aperto al momento. Al prossimo ciclo il bot aprirà al prezzo attuale con target +1.000.")

    st.divider()

    # Radar Live Z-Score (Top Coppie Monitorate)
    st.subheader("📡 Radar Live Z-Score (Top Coppie Monitorate)")

    @st.cache_data(ttl=120)
    def calcola_radar_kraken():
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
        ex = ccxt.kraken({"enableRateLimit": True})
        risultati = []
        for sa, sb, label in coppie_radar:
            try:
                ra = ex.fetch_ohlcv(sa, timeframe="15m", limit=50)
                rb = ex.fetch_ohlcv(sb, timeframe="15m", limit=50)
                ca = np.array([x[4] for x in ra], dtype=float)
                cb = np.array([x[4] for x in rb], dtype=float)
                n = min(len(ca), len(cb))
                if n >= 20:
                    spread = np.log(ca[-n:]) - np.log(cb[-n:])
                    z = (spread[-1] - np.mean(spread)) / (np.std(spread) + 1e-9)
                    risultati.append({"Coppia": label, "Z": round(float(z), 2)})
            except Exception:
                continue
        return pd.DataFrame(risultati)

    df_radar = calcola_radar_kraken()
    if not df_radar.empty:
        df_radar_plot = df_radar.iloc[::-1]
        fig_radar = go.Figure()
        fig_radar.add_trace(go.Bar(
            y=df_radar_plot["Coppia"],
            x=df_radar_plot["Z"],
            orientation="h",
            marker_color="#636EFA",
            name="Z-Score"
        ))
        fig_radar.add_vline(x=-1.75, line_dash="dash", line_color="#00CC96", annotation_text="Long -1.75", annotation_position="top right")
        fig_radar.add_vline(x=1.75, line_dash="dash", line_color="#EF553B", annotation_text="Short +1.75", annotation_position="top right")
        fig_radar.update_layout(
            height=300,
            margin=dict(l=10, r=10, t=25, b=20),
            xaxis_title="Z-Score Attuale (15m)",
            yaxis_title="",
            xaxis=dict(range=[-2.6, 2.6])
        )
        st.plotly_chart(fig_radar, use_container_width=True)
    else:
        st.warning("Dati Radar temporaneamente non disponibili.")

    st.divider()

    # Grafico Live Candele 15m su Kraken
    st.subheader("🕯️ Grafico Live Coppia (Kraken 15m)")
    c_sel1, c_sel2 = st.columns(2)
    sym_chart_a = c_sel1.selectbox("Asset 1", ["SOL/USD", "ETH/USD", "BTC/USD", "LINK/USD", "AVAX/USD", "ADA/USD"], index=0)
    sym_chart_b = c_sel2.selectbox("Asset 2", ["NEAR/USD", "DOT/USD", "SOL/USD", "UNI/USD", "XRP/USD", "ETH/USD"], index=0)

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
        dfa, dfb = carica_candele_coppia(sym_chart_a, sym_chart_b)
        n_min = min(len(dfa), len(dfb))
        spread_live = np.log(dfa["c"].values[-n_min:]) - np.log(dfb["c"].values[-n_min:])
        z_live = (spread_live[-1] - np.mean(spread_live)) / (np.std(spread_live) + 1e-9)

        m1, m2, m3 = st.columns(3)
        m1.metric(sym_chart_a, f"${dfa['c'].iloc[-1]:,.4f}")
        m2.metric(sym_chart_b, f"${dfb['c'].iloc[-1]:,.4f}")
        m3.metric("Z-Score Attuale", f"{z_live:+.2f}")

        fig_candle = go.Figure(data=[go.Candlestick(
            x=dfa["time"],
            open=dfa["o"],
            high=dfa["h"],
            low=dfa["l"],
            close=dfa["c"],
            name=sym_chart_a
        )])
        fig_candle.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=20), xaxis_rangeslider_visible=False)
        st.plotly_chart(fig_candle, use_container_width=True)
    except Exception as e:
        st.warning(f"Errore caricamento grafico live: {e}")

    st.divider()

    st.subheader("📌 Ordini Limite in Attesa nel Range (±0,15%)")
    if ord_limite:
        st.dataframe(pd.DataFrame(ord_limite), use_container_width=True, hide_index=True)
    else:
        st.info("Nessun ordine Limite in attesa al momento.")

    st.subheader("📂 Posizioni Aperte a Mercato")
    if pos_aperte:
        st.dataframe(pd.DataFrame(pos_aperte), use_container_width=True, hide_index=True)
    else:
        st.info("Nessuna posizione aperta al momento.")

    st.subheader("✅ Storico Operazioni Chiuse")
    storico_op = wallet.get("storico_operazioni", [])
    if storico_op:
        st.dataframe(pd.DataFrame(storico_op).iloc[::-1], use_container_width=True, hide_index=True)
    else:
        st.info("Nessuna operazione chiusa registrata finora.")

    st.subheader("📜 Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    if log_puliti:
        for riga in log_puliti[:25]:
            st.text(riga)
    else:
        st.info("Nessun log disponibile.")


# ==============================================================================
# TAB 2: LABORATORIO & BACKTEST (CON CURVA PROFITTI + SEGNALI Z-SCORE)
# ==============================================================================
with tab2:
    with st.expander("⚙️ Apri / Chiudi Parametri di Simulazione", expanded=True):
        p_col1, p_col2 = st.columns(2)
        with p_col1:
            mercato_bt = st.radio("Seleziona Mercato", ["Criptovalute 24/7", "Azioni / Commodity USA"], horizontal=True)
            cap_sim_bt = st.number_input("Capitale Simulato ($)", min_value=100, max_value=1000000, value=1000, step=100)
            if mercato_bt == "Criptovalute 24/7":
                asset_a = st.text_input("Asset A", value="ETH-USD")
                asset_b = st.text_input("Asset B", value="SOL-USD")
            else:
                asset_a = st.text_input("Asset A", value="KO")
                asset_b = st.text_input("Asset B", value="PEP")
        with p_col2:
            periodo_bt = st.selectbox("Periodo storico", ["6mo", "1y", "2y", "5y"], index=0)
            finestra_bt = st.slider("Finestra Mobile (giorni)", min_value=10, max_value=60, value=20)
            soglia_in_bt = st.slider("Soglia Ingresso Z", min_value=1.00, max_value=3.50, value=1.75, step=0.05)
            soglia_out_bt = st.slider("Soglia Uscita Z", min_value=0.00, max_value=1.00, value=0.15, step=0.05)
            comm_bt = st.number_input("Commissione per trade (%)", min_value=0.0, max_value=1.0, value=0.05, step=0.01)

    if st.button("🚀 Avvia Backtest & Verifica Segnale", type="primary"):
        try:
            df_a = yf.download(asset_a, period=periodo_bt, interval="1d", progress=False)
            df_b = yf.download(asset_b, period=periodo_bt, interval="1d", progress=False)
            if isinstance(df_a.columns, pd.MultiIndex):
                df_a.columns = df_a.columns.get_level_values(0)
            if isinstance(df_b.columns, pd.MultiIndex):
                df_b.columns = df_b.columns.get_level_values(0)

            df_join = pd.DataFrame({
                "A": df_a["Close"],
                "B": df_b["Close"]
            }).dropna()

            if len(df_join) < finestra_bt + 10:
                st.error("Dati storici insufficienti per il periodo selezionato.")
            else:
                _, p_val, _ = coint(np.log(df_join["A"]), np.log(df_join["B"]))
                spread = np.log(df_join["A"]) - np.log(df_join["B"])
                mean_s = spread.rolling(finestra_bt).mean()
                std_s = spread.rolling(finestra_bt).std()
                z_series = (spread - mean_s) / (std_s + 1e-9)

                equity = float(cap_sim_bt)
                equity_curve = []
                pos = 0
                entry_spread = 0.0
                trades = []
                long_pts_x, long_pts_y = [], []
                short_pts_x, short_pts_y = [], []

                for idx in range(len(df_join)):
                    dt_curr = df_join.index[idx]
                    z_val = z_series.iloc[idx]
                    sp_val = spread.iloc[idx]

                    if pd.isna(z_val):
                        equity_curve.append(equity)
                        continue

                    if pos == 0:
                        if z_val <= -soglia_in_bt:
                            pos = 1
                            entry_spread = sp_val
                            long_pts_x.append(dt_curr)
                            long_pts_y.append(z_val)
                        elif z_val >= soglia_in_bt:
                            pos = -1
                            entry_spread = sp_val
                            short_pts_x.append(dt_curr)
                            short_pts_y.append(z_val)
                    elif pos == 1 and z_val >= -soglia_out_bt:
                        ret = (sp_val - entry_spread) - 2 * (comm_bt / 100.0)
                        pnl = equity * ret
                        equity += pnl
                        trades.append(pnl)
                        pos = 0
                    elif pos == -1 and z_val <= soglia_out_bt:
                        ret = (entry_spread - sp_val) - 2 * (comm_bt / 100.0)
                        pnl = equity * ret
                        equity += pnl
                        trades.append(pnl)
                        pos = 0

                    equity_curve.append(equity)

                eq_arr = np.array(equity_curve)
                peak = np.maximum.accumulate(eq_arr)
                dd = (eq_arr - peak) / peak
                max_dd = float(np.min(dd) * 100) if len(dd) > 0 else 0.0
                rend_netto = ((equity - cap_sim_bt) / cap_sim_bt) * 100
                daily_ret = pd.Series(eq_arr).pct_change().dropna()
                sharpe = float((daily_ret.mean() / (daily_ret.std() + 1e-9)) * np.sqrt(252)) if len(daily_ret) > 2 else 0.0
                win_rate = (sum(1 for t in trades if t > 0) / len(trades) * 100) if trades else 0.0

                if p_val < 0.05:
                    st.success(f"Test Cointegrazione p-value: {p_val:.4f} (Valido < 0.05) | Win Rate: {win_rate:.1f}%")
                else:
                    st.info(f"Test Cointegrazione p-value: {p_val:.4f} (Valido se < 0.05) | Win Rate: {win_rate:.1f}%")

                bk1, bk2, bk3, bk4 = st.columns(4)
                bk1.metric("Rendimento Netto", f"{rend_netto:+.2f}%", f"${equity - cap_sim_bt:+.2f}")
                bk2.metric("Max Drawdown", f"{max_dd:.2f}%")
                bk3.metric("Sharpe Ratio", f"{sharpe:.2f}")
                bk4.metric("Cicli Completati", f"{len(trades)}")

                # Grafico 1: Curva dei Profitti
                st.subheader(f"Curva dei Profitti (Capitale iniziale = {cap_sim_bt})")
                fig_eq = go.Figure()
                fig_eq.add_trace(go.Scatter(
                    x=df_join.index,
                    y=eq_arr,
                    mode="lines",
                    name="Capitale",
                    line=dict(color="#00CC96", width=2)
                ))
                fig_eq.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=20))
                st.plotly_chart(fig_eq, use_container_width=True)

                # Grafico 2: Andamento Z-Score e Segnali
                st.subheader("Andamento Z-Score e Segnali")
                fig_z = go.Figure()
                fig_z.add_trace(go.Scatter(
                    x=df_join.index,
                    y=z_series,
                    mode="lines",
                    name="Z-Score",
                    line=dict(color="#3366CC", width=1.8)
                ))
                fig_z.add_hline(y=soglia_in_bt, line_dash="dash", line_color="#EF553B", annotation_text="Short Spread")
                fig_z.add_hline(y=-soglia_in_bt, line_dash="dash", line_color="#00CC96", annotation_text="Long Spread")
                if long_pts_x:
                    fig_z.add_trace(go.Scatter(
                        x=long_pts_x, y=long_pts_y, mode="markers", name="Long",
                        marker=dict(symbol="triangle-up", size=10, color="#00CC96")
                    ))
                if short_pts_x:
                    fig_z.add_trace(go.Scatter(
                        x=short_pts_x, y=short_pts_y, mode="markers", name="Short",
                        marker=dict(symbol="triangle-down", size=10, color="#EF553B")
                    ))
                fig_z.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=20))
                st.plotly_chart(fig_z, use_container_width=True)

                # Auto-attivazione se il segnale statistico è positivo
                if p_val < 0.05 and win_rate >= 60.0 and len(trades) >= 2:
                    ok_gh, msg_gh = salva_coppia_su_github(asset_a, asset_b, soglia_in_bt, p_val, win_rate)
                    if ok_gh:
                        st.success(f"🤖 AUTO-ATTIVAZIONE COMPLETATA: {msg_gh}")
                    else:
                        st.warning(f"Segnale positivo rilevato! Per attivazione remota su GitHub: {msg_gh}")
        except Exception as e:
            st.error(f"Errore durante il backtest: {e}")


# ==============================================================================
# TAB 3: ANALISI STORICA 5 ANNI (2021-2026), RITARDI & FIBONACCI DA 1 EURO
# ==============================================================================
with tab3:
    st.subheader("⚽ Top 5 Campionati Europei (2021–2026) — Ritardi & Progressione Fibonacci")

    LEGHE_TOP5 = {
        "Italia (Serie A)": "I1",
        "Inghilterra (Premier League)": "E0",
        "Spagna (La Liga)": "SP1",
        "Germania (Bundesliga)": "D1",
        "Francia (Ligue 1)": "F1",
    }

    @st.cache_data(ttl=3600)
    def carica_storico_top5():
        stagioni = ["2122", "2223", "2324", "2425", "2526", "2627"]
        records = []
        for nome_lega, codice in LEGHE_TOP5.items():
            for stg in stagioni:
                url = f"https://www.football-data.co.uk/mmz4281/{stg}/{codice}.csv"
                try:
                    df_raw = pd.read_csv(url, encoding="latin1")
                    req_cols = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]
                    if not all(c in df_raw.columns for c in req_cols):
                        continue
                    df_raw = df_raw.dropna(subset=req_cols)
                    for _, row in df_raw.iterrows():
                        dt_parsed = pd.to_datetime(str(row["Date"]), dayfirst=True, errors="coerce")
                        if pd.isna(dt_parsed):
                            continue
                        hg = int(row["FTHG"])
                        ag = int(row["FTAG"])
                        score_match = f"{hg}:{ag}"

                        avg_h = float(row["AvgH"]) if "AvgH" in row and pd.notna(row["AvgH"]) else (float(row["B365H"]) if "B365H" in row and pd.notna(row["B365H"]) else 2.20)
                        avg_d = float(row["AvgD"]) if "AvgD" in row and pd.notna(row["AvgD"]) else (float(row["B365D"]) if "B365D" in row and pd.notna(row["B365D"]) else 3.40)
                        avg_a = float(row["AvgA"]) if "AvgA" in row and pd.notna(row["AvgA"]) else (float(row["B365A"]) if "B365A" in row and pd.notna(row["B365A"]) else 3.20)

                        # Vista squadra di casa
                        records.append({
                            "Data": dt_parsed.date(),
                            "Anno": dt_parsed.year,
                            "Campionato": nome_lega,
                            "Squadra": str(row["HomeTeam"]).strip(),
                            "Avversario": str(row["AwayTeam"]).strip(),
                            "Dove": "Casa",
                            "RisultatoSquadra": f"{hg}:{ag}",
                            "RisultatoMatch": score_match,
                            "Quota1X2": avg_h,
                            "QuotaD": avg_d,
                            "QuotaOpp": avg_a
                        })
                        # Vista squadra in trasferta (punteggio letto dal punto di vista della squadra selezionata)
                        records.append({
                            "Data": dt_parsed.date(),
                            "Anno": dt_parsed.year,
                            "Campionato": nome_lega,
                            "Squadra": str(row["AwayTeam"]).strip(),
                            "Avversario": str(row["HomeTeam"]).strip(),
                            "Dove": "Trasferta",
                            "RisultatoSquadra": f"{ag}:{hg}",
                            "RisultatoMatch": score_match,
                            "Quota1X2": avg_a,
                            "QuotaD": avg_d,
                            "QuotaOpp": avg_h
                        })
                except Exception:
                    continue
        if not records:
            return pd.DataFrame()
        df_all = pd.DataFrame(records)
        df_all = df_all.sort_values("Data").reset_index(drop=True)
        return df_all

    with st.spinner("Caricamento storico 2021–2026 dei 5 campionati europei..."):
        df_calcio = carica_storico_top5()

    if df_calcio.empty:
        st.error("Impossibile scaricare i dati storici in questo momento.")
    else:
        # Filtri Campionato e Squadre
        f_col1, f_col2 = st.columns([1, 2])
        with f_col1:
            campionati_sel = st.multiselect(
                "Campionati",
                options=list(LEGHE_TOP5.keys()),
                default=list(LEGHE_TOP5.keys())
            )
        df_lega = df_calcio[df_calcio["Campionato"].isin(campionati_sel)] if campionati_sel else df_calcio
        tutte_squadre = sorted(df_lega["Squadra"].unique().tolist())

        with f_col2:
            sel_tutte = st.checkbox("Seleziona TUTTE le squadre dei campionati scelti", value=False)
            if sel_tutte:
                squadre_sel = tutte_squadre
                st.caption(f"Selezionate tutte le {len(squadre_sel)} squadre.")
            else:
                default_sq = [s for s in ["Inter", "Milan", "Juventus", "Napoli", "Real Madrid", "Barcelona", "Man City", "Arsenal", "Bayern Munich", "Paris SG"] if s in tutte_squadre]
                squadre_sel = st.multiselect(
                    "Squadre da analizzare",
                    options=tutte_squadre,
                    default=default_sq[:5] if default_sq else tutte_squadre[:5]
                )

        # Filtri Calendario gg/mm/aa
        min_dt = df_calcio["Data"].min()
        max_dt = df_calcio["Data"].max()

        cal_c1, cal_c2, cal_c3 = st.columns([1.2, 1, 1])
        with cal_c1:
            preset_periodo = st.selectbox(
                "Filtro rapido periodo",
                ["Tutto lo storico (2021–2026)", "Solo Anno 2026", "Solo Anno 2025", "Ultimi 12 Mesi", "Intervallo Personalizzato"],
                index=0
            )
        if preset_periodo == "Solo Anno 2026":
            d_start_def = max(min_dt, date(2026, 1, 1))
            d_end_def = max_dt
        elif preset_periodo == "Solo Anno 2025":
            d_start_def = max(min_dt, date(2025, 1, 1))
            d_end_def = min(max_dt, date(2025, 12, 31))
        elif preset_periodo == "Ultimi 12 Mesi":
            d_start_def = max(min_dt, max_dt - timedelta(days=365))
            d_end_def = max_dt
        else:
            d_start_def = min_dt
            d_end_def = max_dt

        with cal_c2:
            data_da = st.date_input("Dal (gg/mm/aa)", value=d_start_def, min_value=min_dt, max_value=max_dt, format="DD/MM/YYYY")
        with cal_c3:
            data_a = st.date_input("Al (gg/mm/aa)", value=d_end_def, min_value=min_dt, max_value=max_dt, format="DD/MM/YYYY")

        # Flag sugli 8 risultati esatti
        st.markdown("**Seleziona i risultati esatti da tracciare (dal punto di vista della squadra):**")
        risultati_possibili = ["2:1", "1:2", "3:1", "1:3", "1:1", "2:2", "2:3", "3:2"]
        flag_cols = st.columns(8)
        risultati_attivi = []
        for idx_r, ris in enumerate(risultati_possibili):
            default_chk = True if ris in ["2:1", "1:2"] else False
            if flag_cols[idx_r].checkbox(ris, value=default_chk, key=f"chk_{ris}"):
                risultati_attivi.append(ris)

        st.divider()

        # Parametri Simulazione Fibonacci con somma iniziale di 1 euro a squadra
        st.markdown("### 🌀 Simulazione Progressione Fibonacci (Puntata iniziale: 1,00 € a squadra)")
        fib_c1, fib_c2, fib_c3 = st.columns(3)
        with fib_c1:
            puntata_base_fib = st.number_input(
                "Puntata iniziale per squadra (€)",
                min_value=1.0,
                max_value=500.0,
                value=1.0,
                step=1.0,
                help="Parte da 1,00 € per squadra e segue la sequenza di Fibonacci (1, 1, 2, 3, 5, 8, 13...) ad ogni turno senza uscita, resettandosi a 1,00 € appena esce uno dei risultati spuntati."
            )
        with fib_c2:
            max_step_fib = st.slider(
                "Tetto massimo step Fibonacci (stop-loss ciclo)",
                min_value=3,
                max_value=20,
                value=10,
                help="Limita l'esposizione massima consecutiva della serie di Fibonacci (es. 10 step = max 55x la puntata base) per evitare esposizioni infinite."
            )
        with fib_c3:
            tipo_quota_fib = st.selectbox(
                "Calcolo quota risultato esatto",
                ["Quote Medie Bookmaker Reali (dinamiche)", "Quote Fisse Standard"],
                index=0
            )

        if not squadre_sel or not risultati_attivi:
            st.warning("Seleziona almeno una squadra e almeno un risultato esatto per avviare l'analisi.")
        else:
            df_filt = df_lega[
                (df_lega["Squadra"].isin(squadre_sel)) &
                (df_lega["Data"] >= data_da) &
                (df_lega["Data"] <= data_a)
            ].sort_values(["Squadra", "Data"]).reset_index(drop=True)

            if df_filt.empty:
                st.info("Nessuna partita trovata con i filtri selezionati.")
            else:
                def stima_quota_esatta(row, ris_str, usa_bookmaker=True):
                    base_map = {
                        "2:1": 8.50, "1:2": 9.50,
                        "3:1": 15.00, "1:3": 18.00,
                        "1:1": 6.80, "2:2": 13.50,
                        "2:3": 26.00, "3:2": 24.00
                    }
                    q_base = base_map.get(ris_str, 9.0)
                    if not usa_bookmaker:
                        return q_base
                    hg_s, ag_s = map(int, ris_str.split(":"))
                    if hg_s > ag_s:
                        fattore = max(0.65, min(2.20, float(row["Quota1X2"]) / 2.10))
                    elif hg_s < ag_s:
                        fattore = max(0.65, min(2.40, float(row["QuotaOpp"]) / 2.80))
                    else:
                        fattore = max(0.75, min(1.60, float(row["QuotaD"]) / 3.30))
                    return round(q_base * fattore, 2)

                usa_bm = (tipo_quota_fib == "Quote Medie Bookmaker Reali (dinamiche)")

                # Genera sequenza di Fibonacci fino a max_step_fib
                fib_seq = [1, 1]
                while len(fib_seq) < max_step_fib:
                    fib_seq.append(fib_seq[-1] + fib_seq[-2])

                # Calcolo simulazione Fibonacci squadra per squadra
                riepilogo_squadre_fib = []
                storico_giocate_fib = []
                esposizione_picco_tot = 0.0

                for sq in squadre_sel:
                    df_sq = df_filt[df_filt["Squadra"] == sq].sort_values("Data").reset_index(drop=True)
                    if df_sq.empty:
                        continue

                    step_idx = 0
                    tot_puntato_sq = 0.0
                    tot_vinto_sq = 0.0
                    picco_esposizione_sq = 0.0
                    cicli_chiusi_sq = 0
                    reset_stoploss_sq = 0

                    for _, m_row in df_sq.iterrows():
                        moltiplicatore = fib_seq[step_idx]
                        puntata_turno_tot = round(puntata_base_fib * moltiplicatore, 2)
                        puntata_per_ris = round(puntata_turno_tot / len(risultati_attivi), 4)

                        tot_puntato_sq += puntata_turno_tot
                        if puntata_turno_tot > picco_esposizione_sq:
                            picco_esposizione_sq = puntata_turno_tot

                        ris_uscito = m_row["RisultatoSquadra"]
                        centrato = ris_uscito in risultati_attivi
                        vincita_turno = 0.0
                        quota_applicata = 0.0

                        if centrato:
                            quota_applicata = stima_quota_esatta(m_row, ris_uscito, usa_bm)
                            vincita_turno = round(puntata_per_ris * quota_applicata, 2)
                            tot_vinto_sq += vincita_turno
                            cicli_chiusi_sq += 1
                            step_idx = 0  # Reset Fibonacci a 1€ dopo la vincita
                        else:
                            if step_idx + 1 < max_step_fib:
                                step_idx += 1
                            else:
                                step_idx = 0  # Reset al tetto massimo impostato
                                reset_stoploss_sq += 1

                        storico_giocate_fib.append({
                            "Data": m_row["Data"].strftime("%d/%m/%y"),
                            "DataSort": m_row["Data"],
                            "Campionato": m_row["Campionato"],
                            "Squadra": sq,
                            "Avversario": m_row["Avversario"],
                            "Dove": m_row["Dove"],
                            "Risultato": ris_uscito,
                            "Step Fib": f"#{moltiplicatore}x",
                            "Puntata (€)": puntata_turno_tot,
                            "Esito": "✅ Preso" if centrato else "❌ No",
                            "Quota": quota_applicata if centrato else "-",
                            "Vincita (€)": vincita_turno,
                            "Netto Turno (€)": round(vincita_turno - puntata_turno_tot, 2)
                        })

                    utile_sq = round(tot_vinto_sq - tot_puntato_sq, 2)
                    roi_sq = round((utile_sq / tot_puntato_sq * 100), 2) if tot_puntato_sq > 0 else 0.0
                    esposizione_picco_tot += picco_esposizione_sq

                    riepilogo_squadre_fib.append({
                        "Squadra": sq,
                        "Campionato": df_sq["Campionato"].iloc[0],
                        "Partite": len(df_sq),
                        "Centri": cicli_chiusi_sq,
                        "Puntata Base (€)": puntata_base_fib,
                        "Picco Puntata (€)": round(picco_esposizione_sq, 2),
                        "Totale Scommesso (€)": round(tot_puntato_sq, 2),
                        "Totale Incassato (€)": round(tot_vinto_sq, 2),
                        "Utile Netto (€)": utile_sq,
                        "ROI (%)": roi_sq,
                        "Reset Stop-Loss": reset_stoploss_sq
                    })

                df_fib_sq = pd.DataFrame(riepilogo_squadre_fib).sort_values("Utile Netto (€)", ascending=False)
                df_giocate_all = pd.DataFrame(storico_giocate_fib).sort_values("DataSort").reset_index(drop=True)

                tot_scommesso_glob = df_fib_sq["Totale Scommesso (€)"].sum()
                tot_incassato_glob = df_fib_sq["Totale Incassato (€)"].sum()
                utile_glob = round(tot_incassato_glob - tot_scommesso_glob, 2)
                roi_glob = round((utile_glob / tot_scommesso_glob * 100), 2) if tot_scommesso_glob > 0 else 0.0

                fk1, fk2, fk3, fk4 = st.columns(4)
                fk1.metric("Puntata Iniziale", f"{puntata_base_fib:.2f} € / squadra", f"{len(df_fib_sq)} squadre")
                fk2.metric("Volume Totale Scommesso", f"{tot_scommesso_glob:,.2f} €", f"Picco max: {df_fib_sq['Picco Puntata (€)'].max():.2f} €")
                fk3.metric("Totale Incassato", f"{tot_incassato_glob:,.2f} €", f"{int(df_fib_sq['Centri'].sum())} centri")
                fk4.metric("Utile Netto Fibonacci", f"{utile_glob:+,.2f} €", f"ROI: {roi_glob:+.2f}%")

                # Curva cumulativa del saldo Fibonacci nel tempo
                df_giocate_all["Utile Cumulato (€)"] = df_giocate_all["Netto Turno (€)"].cumsum()
                fig_fib = go.Figure()
                fig_fib.add_trace(go.Scatter(
                    x=df_giocate_all["Data"],
                    y=df_giocate_all["Utile Cumulato (€)"],
                    mode="lines",
                    name="Utile Cumulato (€)",
                    line=dict(color="#00CC96" if utile_glob >= 0 else "#EF553B", width=2.2)
                ))
                fig_fib.add_hline(y=0, line_dash="dash", line_color="gray")
                fig_fib.update_layout(
                    title="Andamento Utile/Perdita Cumulato — Metodo Fibonacci (Base 1€ a squadra)",
                    height=280,
                    margin=dict(l=10, r=10, t=35, b=20),
                    yaxis_title="Utile Netto (€)"
                )
                st.plotly_chart(fig_fib, use_container_width=True)

                st.markdown("#### 🏆 Classifica Rendimento Fibonacci per Squadra")
                st.dataframe(df_fib_sq, use_container_width=True, hide_index=True)

                st.divider()

                # ==============================================================
                # STORICO RISULTATI ESATTI (2021-2026) & TABELLA RITARDI
                # ==============================================================
                st.markdown("### ⏳ Storico Ultimi 5 Anni (2021–2026): Risultati Esatti e Ritardi")

                righe_ritardi = []
                for sq in squadre_sel:
                    df_sq_r = df_filt[df_filt["Squadra"] == sq].sort_values("Data").reset_index(drop=True)
                    if df_sq_r.empty:
                        continue
                    tot_part = len(df_sq_r)
                    for ris_target in risultati_attivi:
                        uscite_idx = df_sq_r.index[df_sq_r["RisultatoSquadra"] == ris_target].tolist()
                        n_uscite = len(uscite_idx)
                        if n_uscite == 0:
                            rit_attuale = tot_part
                            rit_max = tot_part
                            rit_medio = float(tot_part)
                            ultima_data = "Mai nel periodo"
                        else:
                            rit_attuale = (tot_part - 1) - uscite_idx[-1]
                            intervalli = [uscite_idx[0]] + [uscite_idx[i] - uscite_idx[i - 1] - 1 for i in range(1, n_uscite)] + [rit_attuale]
                            rit_max = max(intervalli)
                            rit_medio = round(float(np.mean(intervalli)), 1)
                            ultima_data = df_sq_r.loc[uscite_idx[-1], "Data"].strftime("%d/%m/%y")

                        pressione = round(rit_attuale / rit_medio, 2) if rit_medio > 0 else 0.0
                        freq_pct = round((n_uscite / tot_part) * 100, 1)

                        righe_ritardi.append({
                            "Squadra": sq,
                            "Risultato": ris_target,
                            "Partite": tot_part,
                            "Uscite": n_uscite,
                            "Freq (%)": freq_pct,
                            "Ritardo Attuale": rit_attuale,
                            "Ritardo Medio": rit_medio,
                            "Ritardo Max 5Y": rit_max,
                            "Indice Pressione": pressione,
                            "Ultima Uscita": ultima_data
                        })

                df_ritardi = pd.DataFrame(righe_ritardi).sort_values(["Ritardo Attuale", "Indice Pressione"], ascending=False)

                if not df_ritardi.empty:
                    top_rit = df_ritardi.iloc[0]
                    top_press = df_ritardi.sort_values("Indice Pressione", ascending=False).iloc[0]

                    rk1, rk2, rk3 = st.columns(3)
                    rk1.metric("🔥 Maggior Ritardo Assoluto", f"{top_rit['Squadra']} ({top_rit['Risultato']})", f"{top_rit['Ritardo Attuale']} partite")
                    rk2.metric("⚡ Massima Pressione Statistica", f"{top_press['Squadra']} ({top_press['Risultato']})", f"{top_press['Indice Pressione']}x la media")
                    rk3.metric("📅 Partite Analizzate", f"{len(df_filt)}", f"Dal {data_da.strftime('%d/%m/%y')} al {data_a.strftime('%d/%m/%y')}")

                    df_top_chart = df_ritardi.head(15)
                    fig_rit = go.Figure()
                    fig_rit.add_trace(go.Bar(
                        x=df_top_chart["Squadra"] + " (" + df_top_chart["Risultato"] + ")",
                        y=df_top_chart["Ritardo Attuale"],
                        name="Ritardo Attuale",
                        marker_color="#EF553B"
                    ))
                    fig_rit.add_trace(go.Bar(
                        x=df_top_chart["Squadra"] + " (" + df_top_chart["Risultato"] + ")",
                        y=df_top_chart["Ritardo Max 5Y"],
                        name="Ritardo Massimo 5 Anni",
                        marker_color="#636EFA"
                    ))
                    fig_rit.update_layout(
                        barmode="group",
                        title="Top 15 Ritardi Attuali vs Massimo Storico (2021–2026)",
                        height=300,
                        margin=dict(l=10, r=10, t=35, b=20)
                    )
                    st.plotly_chart(fig_rit, use_container_width=True)

                    st.dataframe(df_ritardi, use_container_width=True, hide_index=True)

                # Tabella distribuzione risultati esatti anno per anno (2021-2026)
                st.markdown("#### 📊 Distribuzione Risultati Esatti per Anno (2021–2026)")
                df_anni_pivot = df_filt[df_filt["RisultatoSquadra"].isin(risultati_possibili)].pivot_table(
                    index="Anno",
                    columns="RisultatoSquadra",
                    values="Squadra",
                    aggfunc="count",
                    fill_value=0
                )
                st.dataframe(df_anni_pivot, use_container_width=True)

                with st.expander("📋 Dettaglio Partite & Giocate Fibonacci (gg/mm/aa)"):
                    st.dataframe(
                        df_giocate_all.drop(columns=["DataSort", "Utile Cumulato (€)"]).iloc[::-1],
                        use_container_width=True,
                        hide_index=True
                    )
