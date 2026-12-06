import streamlit as st
import pandas as pd
import numpy as np
import json
import os
import requests
import base64
from datetime import datetime, date, timedelta, timezone
import ccxt
import yfinance as yf
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
import plotly.graph_objects as go

st.set_page_config(
    page_title="BarbyFound Quant & Auto-Bot Lab",
    page_icon="📈",
    layout="wide"
)

WALLET_FILE = "paper_wallet.json"

def carica_wallet():
    default = {
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "btc_profitto_totale": 0.0,
        "fee_pagate": 0.0,
        "volume_30gg": 0.0,
        "btc_lotti": [],
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiuse": [],
        "coppie_custom": [],
        "storico_equity": [],
        "log": []
    }
    if os.path.exists(WALLET_FILE):
        try:
            with open(WALLET_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in default.items():
                if k not in data:
                    data[k] = v
            return data
        except Exception:
            pass
    return default

def aggiorna_wallet_su_github(nuovo_wallet, messaggio_commit="Auto-attivazione coppia da Backtest"):
    token = st.secrets.get("GITHUB_TOKEN", "")
    repo = st.secrets.get("GITHUB_REPO", "Barbycripto/Barby-found")
    if not token:
        return False, "GITHUB_TOKEN non configurato nei Secrets di Streamlit."
    url = f"https://api.github.com/repos/{repo}/contents/{WALLET_FILE}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    try:
        r_get = requests.get(url, headers=headers, timeout=10)
        sha = r_get.json().get("sha") if r_get.status_code == 200 else None
        contenuto_b64 = base64.b64encode(json.dumps(nuovo_wallet, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        payload = {
            "message": messaggio_commit,
            "content": contenuto_b64
        }
        if sha:
            payload["sha"] = sha
        r_put = requests.put(url, headers=headers, json=payload, timeout=10)
        if r_put.status_code in (200, 201):
            wf_url = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
            requests.post(wf_url, headers=headers, json={"ref": "main"}, timeout=8)
            return True, "Coppia salvata su GitHub e bot avviato automaticamente!"
        return False, f"Errore GitHub API: {r_put.status_code}"
    except Exception as e:
        return False, f"Errore connessione GitHub: {str(e)[:80]}"

# Header
col_title, col_btn = st.columns([5, 1])
with col_title:
    st.title("📈 BarbyFound Quant & Auto-Bot Lab")
with col_btn:
    st.write("")
    if st.button("🔄 Aggiorna Live", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

wallet = carica_wallet()

tab1, tab2, tab3 = st.tabs([
    "📡 Portafoglio Bot Live",
    "🧪 Laboratorio & Backtest",
    "⚽ Analisi Storica Calcio & Ritardi (2021–2026)"
])

# ==============================================================================
# TAB 1: PORTAFOGLIO BOT LIVE
# ==============================================================================
with tab1:
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    vault = float(wallet.get("profit_vault", 0.0))
    btc_lotti = wallet.get("btc_lotti", [])
    pos_aperte = wallet.get("posizioni_aperte", [])
    ordini_lim = wallet.get("ordini_limite", [])
    storico_ch = wallet.get("storico_chiuse", [])
    fee_tot = float(wallet.get("fee_pagate", 0.0))

    impegnato_btc = sum(float(l.get("costo_usd", 0)) for l in btc_lotti)
    impegnato_coppie = sum(float(p.get("allocazione", 0)) for p in pos_aperte)
    totale_impegnato = impegnato_btc + impegnato_coppie
    patrimonio_totale = cap_disp + totale_impegnato + vault

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💼 Capitale Operativo", f"€{cap_disp:,.2f}", f"Impegnato: €{totale_impegnato:,.2f}")
    k2.metric("🏦 Cassaforte Profitti (Isolati)", f"€{vault:,.2f}", "100% Utili Protetti")
    k3.metric("⚡ Strategia BTC (+1.000)", f"{len(btc_lotti)} Lotti Attivi", f"Profitto BTC: €{wallet.get('btc_profitto_totale', 0.0):,.2f}")
    k4.metric("💎 Patrimonio Complessivo", f"€{patrimonio_totale:,.2f}", f"Fee pagate: €{fee_tot:,.2f}")

    st.divider()

    # Strategia Continua BTC
    st.subheader("⚡ Strategia Continua BTC (Kraken Live — Target +€1.000)")
    if btc_lotti:
        df_btc = pd.DataFrame(btc_lotti)
        st.dataframe(df_btc, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC aperto in questo istante. Il bot aprirà il prossimo lotto al prezzo attuale al ciclo successivo.")

    st.divider()

    # Radar Live Z-Score (Top Coppie Monitorate)
    st.subheader("📡 Radar Live Z-Score (Top Coppie Monitorate)")

    @st.cache_data(ttl=180)
    def calcola_radar_zscore():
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
                oa = ex.fetch_ohlcv(sa, timeframe="15m", limit=60)
                ob = ex.fetch_ohlcv(sb, timeframe="15m", limit=60)
                ca = np.log(np.array([x[4] for x in oa]))
                cb = np.log(np.array([x[4] for x in ob]))
                n = min(len(ca), len(cb))
                spread = ca[-n:] - cb[-n:]
                z = (spread[-1] - np.mean(spread)) / (np.std(spread) + 1e-9)
                risultati.append({"Coppia": label, "Z": round(float(z), 2)})
            except Exception:
                risultati.append({"Coppia": label, "Z": 0.0})
        return pd.DataFrame(risultati)

    df_radar = calcola_radar_zscore()
    if not df_radar.empty:
        df_radar_ord = df_radar.iloc[::-1]
        colori_barre = ["#00CC96" if v <= -1.75 else ("#EF553B" if v >= 1.75 else "#636EFA") for v in df_radar_ord["Z"]]
        fig_radar = go.Figure()
        fig_radar.add_trace(go.Bar(
            x=df_radar_ord["Z"],
            y=df_radar_ord["Coppia"],
            orientation="h",
            marker_color=colori_barre,
            text=df_radar_ord["Z"].apply(lambda x: f"{x:+.2f}"),
            textposition="auto"
        ))
        fig_radar.add_vline(x=-1.75, line_dash="dash", line_color="#00CC96", annotation_text="Long -1.75", annotation_position="top right")
        fig_radar.add_vline(x=1.75, line_dash="dash", line_color="#EF553B", annotation_text="Short +1.75", annotation_position="top right")
        fig_radar.update_layout(
            height=330,
            margin=dict(l=10, r=20, t=30, b=20),
            xaxis_title="Z-Score Attuale (15m)",
            xaxis=dict(range=[-2.6, 2.6])
        )
        st.plotly_chart(fig_radar, use_container_width=True)

    st.divider()

    # Monitoraggio Spread Live (15m - Kraken)
    st.subheader("📊 Monitoraggio Spread Live (15m - Kraken)")
    c_sel1, c_sel2 = st.columns(2)
    simb_a = c_sel1.text_input("Simbolo A (Kraken)", value="SOL/USDT")
    simb_b = c_sel2.text_input("Simbolo B (Kraken)", value="NEAR/USDT")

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
        dfa, dfb = carica_candele_coppia(simb_a.strip().upper(), simb_b.strip().upper())
        pa_now = dfa["c"].iloc[-1]
        pb_now = dfb["c"].iloc[-1]
        spread_s = np.log(dfa["c"]) - np.log(dfb["c"])
        z_series = (spread_s - spread_s.mean()) / (spread_s.std() + 1e-9)

        m1, m2, m3 = st.columns(3)
        m1.metric(simb_a.upper(), f"${pa_now:,.4f}")
        m2.metric(simb_b.upper(), f"${pb_now:,.4f}")
        m3.metric("Z-Score Attuale", f"{z_series.iloc[-1]:+.2f}")

        z_o = z_series.shift(1).fillna(z_series)
        z_c = z_series
        z_h = np.maximum(z_o, z_c) + 0.12
        z_l = np.minimum(z_o, z_c) - 0.12

        fig_sp = go.Figure(data=[go.Candlestick(
            x=dfa["time"], open=z_o, high=z_h, low=z_l, close=z_c, name="Z-Score"
        )])
        fig_sp.update_layout(height=300, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=10, b=20))
        st.plotly_chart(fig_sp, use_container_width=True)
    except Exception as e:
        st.warning(f"Impossibile caricare candele live per {simb_a}/{simb_b}: {str(e)[:80]}")

    st.divider()

    # Ordini Limite & Posizioni Aperte
    col_ord, col_pos = st.columns(2)
    with col_ord:
        st.subheader("📌 Ordini Limite in Attesa nel Range (±0,15%)")
        if ordini_lim:
            st.dataframe(pd.DataFrame(ordini_lim), use_container_width=True, hide_index=True)
        else:
            st.info("Nessun ordine Limite in attesa al momento.")

    with col_pos:
        st.subheader("📂 Posizioni Aperte a Mercato")
        if pos_aperte:
            st.dataframe(pd.DataFrame(pos_aperte), use_container_width=True, hide_index=True)
        else:
            st.info("Nessuna posizione aperta al momento.")

    st.divider()

    # Storico Operazioni Chiuse & Log Puliti
    st.subheader("✅ Storico Operazioni Chiuse (Versamenti in Cassaforte)")
    if storico_ch:
        st.dataframe(pd.DataFrame(storico_ch[::-1]), use_container_width=True, hide_index=True)
    else:
        st.caption("Nessuna operazione chiusa registrata finora.")

    st.subheader("📜 Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    if log_puliti:
        for riga in log_puliti[:25]:
            st.text(riga)
    else:
        st.caption("Nessun log disponibile.")


# ==============================================================================
# TAB 2: LABORATORIO & BACKTEST (CURVA PROFITTI + SEGNALI Z-SCORE + AUTO-ATTIVAZIONE)
# ==============================================================================
with tab2:
    with st.expander("⚙️ Apri / Chiudi Parametri di Simulazione", expanded=True):
        p_col1, p_col2 = st.columns(2)
        with p_col1:
            mercato_bt = st.radio("Seleziona Mercato", ["Criptovalute 24/7", "Azioni USA"], horizontal=True)
            cap_sim = st.number_input("Capitale Simulato ($)", min_value=100.0, value=1000.0, step=100.0)
            def_a = "ETH-USD" if mercato_bt == "Criptovalute 24/7" else "KO"
            def_b = "SOL-USD" if mercato_bt == "Criptovalute 24/7" else "PEP"
            ticker_a = st.text_input("Asset A", value=def_a).strip().upper()
            ticker_b = st.text_input("Asset B", value=def_b).strip().upper()

        with p_col2:
            periodo_bt = st.selectbox("Periodo storico", ["6mo", "1y", "2y", "5y"], index=1)
            finestra_mob = st.slider("Finestra Mobile (giorni)", min_value=10, max_value=90, value=30)
            soglia_in = st.slider("Soglia Ingresso Z", min_value=1.0, max_value=3.5, value=1.75, step=0.05)
            soglia_out = st.slider("Soglia Uscita Z", min_value=0.0, max_value=1.0, value=0.15, step=0.05)
            comm_pct = st.number_input("Commissione per trade (%)", min_value=0.0, max_value=1.0, value=0.05, step=0.01)

    if st.button("🚀 Esegui Backtest & Verifica Attivazione Automatica", type="primary", use_container_width=True):
        with st.spinner(f"Analisi statistica in corso su {ticker_a} vs {ticker_b}..."):
            try:
                da = yf.download(ticker_a, period=periodo_bt, progress=False)["Close"].squeeze()
                db = yf.download(ticker_b, period=periodo_bt, progress=False)["Close"].squeeze()
                df_bt = pd.DataFrame({"A": da, "B": db}).dropna()

                if len(df_bt) < finestra_mob + 15:
                    st.error("Dati storici insufficienti per il periodo scelto.")
                else:
                    _, p_val, _ = coint(df_bt["A"], df_bt["B"])
                    hedge_ratio = sm.OLS(df_bt["A"], sm.add_constant(df_bt["B"])).fit().params.iloc[1]
                    spread = df_bt["A"] - hedge_ratio * df_bt["B"]
                    media_mob = spread.rolling(window=finestra_mob).mean()
                    std_mob = spread.rolling(window=finestra_mob).std()
                    df_bt["Z"] = (spread - media_mob) / (std_mob + 1e-9)
                    df_bt = df_bt.dropna().copy()

                    pos = 0
                    entry_val = 0.0
                    equity = cap_sim
                    eq_curve = []
                    trades = []
                    segnali_long_x, segnali_long_y = [], []
                    segnali_short_x, segnali_short_y = [], []

                    for idx, row in df_bt.iterrows():
                        z_val = row["Z"]
                        sp_val = row["A"] - hedge_ratio * row["B"]
                        norm_notional = abs(row["A"]) + abs(hedge_ratio * row["B"])

                        if pos == 0:
                            if z_val <= -soglia_in:
                                pos = 1
                                entry_val = sp_val
                                segnali_long_x.append(idx)
                                segnali_long_y.append(z_val)
                            elif z_val >= soglia_in:
                                pos = -1
                                entry_val = sp_val
                                segnali_short_x.append(idx)
                                segnali_short_y.append(z_val)
                        elif pos == 1 and z_val >= -soglia_out:
                            ret = ((sp_val - entry_val) / (norm_notional + 1e-9)) - (2 * comm_pct / 100.0)
                            pnl = equity * ret
                            equity += pnl
                            trades.append(pnl)
                            pos = 0
                        elif pos == -1 and z_val <= soglia_out:
                            ret = ((entry_val - sp_val) / (norm_notional + 1e-9)) - (2 * comm_pct / 100.0)
                            pnl = equity * ret
                            equity += pnl
                            trades.append(pnl)
                            pos = 0

                        eq_curve.append(equity)

                    df_bt["Equity"] = eq_curve
                    rend_netto_pct = ((equity - cap_sim) / cap_sim) * 100.0
                    pnl_dollari = equity - cap_sim
                    roll_max = df_bt["Equity"].cummax()
                    max_dd = (((df_bt["Equity"] - roll_max) / roll_max).min()) * 100.0
                    rets_daily = df_bt["Equity"].pct_change().dropna()
                    sharpe = (rets_daily.mean() / (rets_daily.std() + 1e-9)) * np.sqrt(252) if len(rets_daily) > 2 else 0.0
                    win_rate = (sum(1 for t in trades if t > 0) / len(trades) * 100.0) if trades else 0.0

                    if p_val < 0.05:
                        st.info(f"✅ Test Cointegrazione p-value: **{p_val:.4f}** (Valido < 0.05) | Win Rate: **{win_rate:.1f}%**")
                    else:
                        st.warning(f"⚠️ Test Cointegrazione p-value: **{p_val:.4f}** (Non cointegrata ≥ 0.05) | Win Rate: **{win_rate:.1f}%**")

                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Rendimento Netto", f"{rend_netto_pct:+.2f}%", f"${pnl_dollari:+,.2f}")
                    m2.metric("Max Drawdown", f"{max_dd:.2f}%")
                    m3.metric("Sharpe Ratio", f"{sharpe:.2f}")
                    m4.metric("Cicli Completati", f"{len(trades)}")

                    st.subheader(f"Curva dei Profitti (Capitale iniziale = {cap_sim:,.0f})")
                    fig_prof = go.Figure()
                    fig_prof.add_trace(go.Scatter(
                        x=df_bt.index, y=df_bt["Equity"],
                        mode="lines", name="Equity",
                        line=dict(color="#00CC96", width=2)
                    ))
                    fig_prof.update_layout(height=300, margin=dict(l=10, r=10, t=15, b=20))
                    st.plotly_chart(fig_prof, use_container_width=True)

                    st.subheader("Andamento Z-Score e Segnali")
                    fig_z = go.Figure()
                    fig_z.add_trace(go.Scatter(
                        x=df_bt.index, y=df_bt["Z"],
                        mode="lines", name="Z-Score",
                        line=dict(color="#1f77b4", width=1.6)
                    ))
                    fig_z.add_hline(y=soglia_in, line_dash="dash", line_color="#EF553B", annotation_text=f"Short +{soglia_in:.2f}")
                    fig_z.add_hline(y=-soglia_in, line_dash="dash", line_color="#00CC96", annotation_text=f"Long -{soglia_in:.2f}")
                    if segnali_long_x:
                        fig_z.add_trace(go.Scatter(
                            x=segnali_long_x, y=segnali_long_y,
                            mode="markers", name="Ingresso Long",
                            marker=dict(symbol="triangle-up", size=10, color="#00CC96")
                        ))
                    if segnali_short_x:
                        fig_z.add_trace(go.Scatter(
                            x=segnali_short_x, y=segnali_short_y,
                            mode="markers", name="Ingresso Short",
                            marker=dict(symbol="triangle-down", size=10, color="#EF553B")
                        ))
                    fig_z.update_layout(height=300, margin=dict(l=10, r=10, t=15, b=20))
                    st.plotly_chart(fig_z, use_container_width=True)

                    # Auto-attivazione automatica sul bot se segnale positivo
                    if p_val < 0.05 and win_rate >= 60.0 and len(trades) >= 2:
                        sym_a_bot = ticker_a.replace("-USD", "/USDT") if "-USD" in ticker_a else ticker_a
                        sym_b_bot = ticker_b.replace("-USD", "/USDT") if "-USD" in ticker_b else ticker_b
                        nuova_entry = {
                            "sym_a": sym_a_bot,
                            "sym_b": sym_b_bot,
                            "soglia_z": float(soglia_in),
                            "p_value": round(float(p_val), 4),
                            "win_rate": round(float(win_rate), 1),
                            "aggiunta_il": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M")
                        }
                        esistenti = [c for c in wallet.get("coppie_custom", []) if not (c.get("sym_a") == sym_a_bot and c.get("sym_b") == sym_b_bot)]
                        esistenti.append(nuova_entry)
                        wallet["coppie_custom"] = esistenti
                        ok_gh, msg_gh = aggiorna_wallet_su_github(wallet, f"Auto-attivazione {sym_a_bot}/{sym_b_bot}")
                        if ok_gh:
                            st.success(f"🤖 Segnale Positivo Rilevato! {msg_gh}")
                        else:
                            st.info(f"🤖 Segnale Positivo Rilevato ({sym_a_bot} vs {sym_b_bot}). Nota: {msg_gh}")

            except Exception as e:
                st.error(f"Errore durante il backtest: {str(e)[:120]}")


# ==============================================================================
# TAB 3: ANALISI STORICA CALCIO TOP 5 CAMPIONATI + RISULTATI ESATTI E RITARDI
# ==============================================================================
with tab3:
    st.subheader("⚽ Storico 5 Anni (2021–2026): Risultati Esatti, Ritardi & Simulazione Bookmaker")

    CAMPIONATI_MAP = {
        "Italia (Serie A)": "I1",
        "Inghilterra (Premier League)": "E0",
        "Spagna (La Liga)": "SP1",
        "Germania (Bundesliga)": "D1",
        "Francia (Ligue 1)": "F1"
    }

    RISULTATI_TARGET = ["2:1", "1:2", "3:1", "1:3", "1:1", "2:2", "2:3", "3:2"]

    QUOTE_BASE_EXACT = {
        "2:1": 8.50,
        "1:2": 10.50,
        "3:1": 13.00,
        "1:3": 19.00,
        "1:1": 6.75,
        "2:2": 13.50,
        "2:3": 26.00,
        "3:2": 23.00
    }

    @st.cache_data(ttl=3600)
    def scarica_storico_calcio_5anni():
        stagioni = ["2122", "2223", "2324", "2425", "2526", "2627"]
        righe = []
        for nome_camp, cod_camp in CAMPIONATI_MAP.items():
            for stg in stagioni:
                url = f"https://www.football-data.co.uk/mmz4281/{stg}/{cod_camp}.csv"
                try:
                    df_raw = pd.read_csv(url, encoding="latin1")
                    if not {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(df_raw.columns):
                        continue
                    df_raw = df_raw.dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]).copy()
                    df_raw["DataObj"] = pd.to_datetime(df_raw["Date"], dayfirst=True, errors="coerce")
                    df_raw = df_raw.dropna(subset=["DataObj"])

                    for _, r in df_raw.iterrows():
                        hg = int(r["FTHG"])
                        ag = int(r["FTAG"])
                        ris_casa = f"{hg}:{ag}"
                        ris_trasf = f"{ag}:{hg}"

                        avg_h = float(r["AvgH"]) if "AvgH" in r and pd.notna(r["AvgH"]) else (float(r["B365H"]) if "B365H" in r and pd.notna(r["B365H"]) else 2.20)
                        avg_d = float(r["AvgD"]) if "AvgD" in r and pd.notna(r["AvgD"]) else (float(r["B365D"]) if "B365D" in r and pd.notna(r["B365D"]) else 3.40)
                        avg_a = float(r["AvgA"]) if "AvgA" in r and pd.notna(r["AvgA"]) else (float(r["B365A"]) if "B365A" in r and pd.notna(r["B365A"]) else 3.20)

                        # Record lato squadra di casa
                        righe.append({
                            "DataObj": r["DataObj"],
                            "Data": r["DataObj"].strftime("%d/%m/%y"),
                            "Anno": r["DataObj"].year,
                            "Campionato": nome_camp,
                            "Squadra": str(r["HomeTeam"]).strip(),
                            "Avversario": str(r["AwayTeam"]).strip(),
                            "Campo": "Casa",
                            "Risultato_Match": f"{hg}:{ag}",
                            "Risultato_Squadra": ris_casa,
                            "Quota_1X2_Squadra": avg_h,
                            "Quota_X": avg_d,
                            "Quota_Opp": avg_a
                        })
                        # Record lato squadra in trasferta (prospettiva squadra: GolFatti:GolSubiti)
                        righe.append({
                            "DataObj": r["DataObj"],
                            "Data": r["DataObj"].strftime("%d/%m/%y"),
                            "Anno": r["DataObj"].year,
                            "Campionato": nome_camp,
                            "Squadra": str(r["AwayTeam"]).strip(),
                            "Avversario": str(r["HomeTeam"]).strip(),
                            "Campo": "Trasferta",
                            "Risultato_Match": f"{hg}:{ag}",
                            "Risultato_Squadra": ris_trasf,
                            "Quota_1X2_Squadra": avg_a,
                            "Quota_X": avg_d,
                            "Quota_Opp": avg_h
                        })
                except Exception:
                    continue
        if not righe:
            return pd.DataFrame()
        df_tot = pd.DataFrame(righe).sort_values("DataObj").reset_index(drop=True)
        return df_tot

    def calcola_quota_bookmaker_reale(row, esito):
        base = QUOTE_BASE_EXACT[esito]
        q_sq = max(1.15, float(row["Quota_1X2_Squadra"]))
        q_x = max(2.20, float(row["Quota_X"]))
        q_op = max(1.15, float(row["Quota_Opp"]))
        if esito in ("2:1", "3:1", "3:2"):
            fattore = np.clip(q_sq / 2.15, 0.65, 2.20)
        elif esito in ("1:2", "1:3", "2:3"):
            fattore = np.clip(q_op / 3.10, 0.65, 2.20)
        else:
            fattore = np.clip(q_x / 3.40, 0.75, 1.65)
        return round(base * fattore, 2)

    with st.spinner("Caricamento storico 2021–2026 dei Top 5 Campionati Europei..."):
        df_calcio = scarica_storico_calcio_5anni()

    if df_calcio.empty:
        st.error("Impossibile scaricare i dati storici in questo momento. Riprova tra qualche istante.")
    else:
        # 1. Filtri Campionato & Squadre
        f_col1, f_col2 = st.columns([1, 2])
        with f_col1:
            camp_scelti = st.multiselect(
                "Campionati (Top 5 Europa)",
                options=list(CAMPIONATI_MAP.keys()),
                default=list(CAMPIONATI_MAP.keys())
            )
        df_camp = df_calcio[df_calcio["Campionato"].isin(camp_scelti)] if camp_scelti else df_calcio
        tutte_le_squadre = sorted(df_camp["Squadra"].unique().tolist())

        with f_col2:
            tutte_flag = st.checkbox("Seleziona TUTTE le squadre dei campionati scelti", value=False)
            if tutte_flag:
                squadre_scelte = tutte_le_squadre
                st.caption(f"Selezionate tutte le **{len(squadre_scelte)}** squadre disponibili.")
            else:
                default_sq = [s for s in ["Inter", "Man City", "Real Madrid", "Bayern Munich", "Paris SG"] if s in tutte_le_squadre]
                if not default_sq and tutte_le_squadre:
                    default_sq = tutte_le_squadre[:5]
                squadre_scelte = st.multiselect(
                    "Squadre da analizzare",
                    options=tutte_le_squadre,
                    default=default_sq
                )

        # 2. Filtri Calendario stile gg/mm/aa
        st.markdown("#### 📅 Filtro Periodo (Calendario gg/mm/aa)")
        cal_c1, cal_c2, cal_c3 = st.columns([2, 1, 1])
        min_d = df_calcio["DataObj"].min().date()
        max_d = df_calcio["DataObj"].max().date()

        with cal_c1:
            preset_data = st.selectbox(
                "Selezione rapida periodo",
                ["Tutto lo storico (2021–2026)", "Solo Anno 2026", "Solo Anno 2025", "Ultimi 12 Mesi", "Intervallo Personalizzato"],
                index=0
            )
        if preset_data == "Solo Anno 2026":
            d_start_def = max(min_d, date(2026, 1, 1))
            d_end_def = max_d
        elif preset_data == "Solo Anno 2025":
            d_start_def = max(min_d, date(2025, 1, 1))
            d_end_def = min(max_d, date(2025, 12, 31))
        elif preset_data == "Ultimi 12 Mesi":
            d_start_def = max(min_d, max_d - timedelta(days=365))
            d_end_def = max_d
        else:
            d_start_def = min_d
            d_end_def = max_d

        with cal_c2:
            data_dal = st.date_input("Dal (gg/mm/aa)", value=d_start_def, min_value=min_d, max_value=max_d, format="DD/MM/YYYY")
        with cal_c3:
            data_al = st.date_input("Al (gg/mm/aa)", value=d_end_def, min_value=min_d, max_value=max_d, format="DD/MM/YYYY")

        # 3. Flag (Checkbox) Risultati Esatti
        st.markdown("#### 🎯 Risultati Esatti da Monitorare e Simulare (Flag)")
        flag_cols = st.columns(8)
        risultati_attivi = []
        for idx_r, ris_code in enumerate(RISULTATI_TARGET):
            with flag_cols[idx_r]:
                checked = st.checkbox(ris_code, value=(ris_code in ["2:1", "1:2", "1:1"]), key=f"flg_{ris_code}")
                if checked:
                    risultati_attivi.append(ris_code)

        # 4. Budget minimo 5 € a squadra
        st.markdown("#### 💶 Simulazione Scommesse con Quote Medie Reali Bookmaker")
        sim_c1, sim_c2 = st.columns([1, 2])
        with sim_c1:
            euro_per_squadra = st.number_input(
                "Budget per singola squadra (€ — min. 5,00 €)",
                min_value=5.0,
                value=5.0,
                step=5.0
            )

        if not squadre_scelte:
            st.warning("Seleziona almeno una squadra per visualizzare lo storico, i ritardi e la simulazione.")
        elif not risultati_attivi:
            st.warning("Spunta almeno un flag tra i risultati esatti (es. 2:1, 1:2, 1:1).")
        else:
            df_filtrato = df_camp[
                (df_camp["Squadra"].isin(squadre_scelte)) &
                (df_camp["DataObj"].dt.date >= data_dal) &
                (df_camp["DataObj"].dt.date <= data_al)
            ].sort_values("DataObj").reset_index(drop=True)

            if df_filtrato.empty:
                st.info("Nessuna partita trovata nell'intervallo calendario selezionato.")
            else:
                # --------------------------------------------------------------
                # NUOVA SEZIONE: ANALISI RITARDI ATTUALI, RITARDI MAX E FREQUENZE (5 ANNI)
                # --------------------------------------------------------------
                st.divider()
                st.subheader("⏱️ Tabella Ritardi Attuali, Ritardi Storici Max & Frequenze (Ultimi 5 Anni)")
                st.caption("Il **Ritardo Attuale** indica quante partite consecutive della squadra (o del filtro) sono trascorse senza che uscisse quel risultato esatto.")

                righe_ritardi = []
                for sq in squadre_scelte:
                    df_sq = df_filtrato[df_filtrato["Squadra"] == sq].sort_values("DataObj").reset_index(drop=True)
                    tot_sq = len(df_sq)
                    if tot_sq == 0:
                        continue
                    for esito in risultati_attivi:
                        uscito_mask = (df_sq["Risultato_Squadra"] == esito).tolist()
                        uscite_tot = sum(uscito_mask)
                        freq_pct = (uscite_tot / tot_sq) * 100.0

                        # Calcolo ritardo attuale (dall'ultima partita giocata all'indietro)
                        rit_attuale = 0
                        ultima_data = "Mai nel periodo"
                        for idx_m in range(tot_sq - 1, -1, -1):
                            if uscito_mask[idx_m]:
                                ultima_data = df_sq.loc[idx_m, "Data"]
                                break
                            rit_attuale += 1

                        # Calcolo ritardo massimo storico nel periodo
                        rit_max = 0
                        corr = 0
                        for flag_u in uscito_mask:
                            if flag_u:
                                if corr > rit_max:
                                    rit_max = corr
                                corr = 0
                            else:
                                corr += 1
                        if corr > rit_max:
                            rit_max = corr

                        rit_medio = round(tot_sq / uscite_tot, 1) if uscite_tot > 0 else float(tot_sq)
                        indice_ritardo = round(rit_attuale / rit_medio, 2) if rit_medio > 0 else 0.0

                        righe_ritardi.append({
                            "Squadra": sq,
                            "Campionato": df_sq["Campionato"].iloc[-1],
                            "Risultato": esito,
                            "Partite": tot_sq,
                            "Uscite (5 Anni)": uscite_tot,
                            "Frequenza %": round(freq_pct, 1),
                            "Ritardo Attuale": rit_attuale,
                            "Ritardo Max": rit_max,
                            "Ritardo Medio": rit_medio,
                            "Indice Pressione (Att/Med)": indice_ritardo,
                            "Ultima Uscita": ultima_data
                        })

                df_ritardi = pd.DataFrame(righe_ritardi).sort_values(
                    by=["Ritardo Attuale", "Indice Pressione (Att/Med)"], ascending=[False, False]
                )

                # Evidenzia i Top Ritardatari assoluti in 3 metriche rapide
                if not df_ritardi.empty:
                    top_r1 = df_ritardi.iloc[0]
                    top_pressione = df_ritardi.sort_values("Indice Pressione (Att/Med)", ascending=False).iloc[0]
                    top_freq = df_ritardi.sort_values("Frequenza %", ascending=False).iloc[0]

                    rc1, rc2, rc3 = st.columns(3)
                    rc1.metric(
                        f"🔥 Maggiore Ritardo Attuale ({top_r1['Risultato']})",
                        f"{top_r1['Squadra']} — {top_r1['Ritardo Attuale']} turni",
                        f"Max storico: {top_r1['Ritardo Max']} | Ultima: {top_r1['Ultima Uscita']}"
                    )
                    rc2.metric(
                        f"⚡ Pressione Statistica Max ({top_pressione['Risultato']})",
                        f"{top_pressione['Squadra']} ({top_pressione['Indice Pressione (Att/Med)']}x)",
                        f"Attuale: {top_pressione['Ritardo Attuale']} vs Medio: {top_pressione['Ritardo Medio']}"
                    )
                    rc3.metric(
                        f"🎯 Più Frequente ({top_freq['Risultato']})",
                        f"{top_freq['Squadra']} — {top_freq['Frequenza %']}%",
                        f"{top_freq['Uscite (5 Anni)']} su {top_freq['Partite']} partite"
                    )

                    st.dataframe(df_ritardi, use_container_width=True, hide_index=True)

                    # Grafico barre dei Top 15 Ritardi Attuali vs Ritardo Max
                    df_top_graf = df_ritardi.head(15).copy()
                    df_top_graf["Etichetta"] = df_top_graf["Squadra"] + " (" + df_top_graf["Risultato"] + ")"
                    fig_rit = go.Figure()
                    fig_rit.add_trace(go.Bar(
                        x=df_top_graf["Etichetta"],
                        y=df_top_graf["Ritardo Attuale"],
                        name="Ritardo Attuale (partite)",
                        marker_color="#EF553B"
                    ))
                    fig_rit.add_trace(go.Bar(
                        x=df_top_graf["Etichetta"],
                        y=df_top_graf["Ritardo Max"],
                        name="Ritardo Massimo Storico",
                        marker_color="#636EFA",
                        opacity=0.55
                    ))
                    fig_rit.update_layout(
                        barmode="group",
                        height=320,
                        margin=dict(l=10, r=10, t=25, b=30),
                        yaxis_title="Partite consecutive senza uscita"
                    )
                    st.plotly_chart(fig_rit, use_container_width=True)

                # --------------------------------------------------------------
                # RIEPILOGO PER ANNO (2021 - 2026) DEI VARI RISULTATI ESATTI
                # --------------------------------------------------------------
                st.divider()
                st.subheader("📊 Distribuzione Risultati Esatti per Singolo Anno (2021–2026)")
                df_filtrato["Centrato"] = df_filtrato["Risultato_Squadra"].isin(risultati_attivi)

                pivot_anni = pd.crosstab(
                    df_filtrato["Anno"],
                    df_filtrato["Risultato_Squadra"]
                )
                for r_code in RISULTATI_TARGET:
                    if r_code not in pivot_anni.columns:
                        pivot_anni[r_code] = 0
                pivot_anni = pivot_anni[RISULTATI_TARGET].copy()
                pivot_anni["Totale Partite"] = df_filtrato.groupby("Anno")["Data"].count()
                pivot_anni["Uscite Flag Attivi"] = df_filtrato.groupby("Anno")["Centrato"].sum()
                pivot_anni["Frequenza Flag %"] = ((pivot_anni["Uscite Flag Attivi"] / pivot_anni["Totale Partite"]) * 100.0).round(1)
                st.dataframe(pivot_anni.reset_index(), use_container_width=True, hide_index=True)

                # --------------------------------------------------------------
                # SIMULAZIONE ECONOMICA CON BUDGET MINIMO 5€ A SQUADRA
                # --------------------------------------------------------------
                st.divider()
                st.subheader("💰 Risultato Simulazione Scommesse (Quote Medie Reali Bookmaker)")

                budget_totale = euro_per_squadra * len(squadre_scelte)
                num_flag = len(risultati_attivi)

                riepilogo_squadre = []
                storico_giocate = []

                for sq in squadre_scelte:
                    df_sq = df_filtrato[df_filtrato["Squadra"] == sq].sort_values("DataObj")
                    if df_sq.empty:
                        continue
                    puntata_per_match = euro_per_squadra / len(df_sq)
                    puntata_per_esito = puntata_per_match / num_flag
                    incasso_sq = 0.0
                    vinte_sq = 0

                    for _, m_row in df_sq.iterrows():
                        ris_reale = m_row["Risultato_Squadra"]
                        vincita_match = 0.0
                        quota_vincente = 0.0
                        if ris_reale in risultati_attivi:
                            quota_vincente = calcola_quota_bookmaker_reale(m_row, ris_reale)
                            vincita_match = puntata_per_esito * quota_vincente
                            incasso_sq += vincita_match
                            vinte_sq += 1

                        storico_giocate.append({
                            "Data": m_row["Data"],
                            "DataObj": m_row["DataObj"],
                            "Campionato": m_row["Campionato"],
                            "Squadra": sq,
                            "Avversario": m_row["Avversario"],
                            "Campo": m_row["Campo"],
                            "Esito Reale": ris_reale,
                            "Centrato": "✅ SÌ" if vincita_match > 0 else "❌ NO",
                            "Quota Bookmaker": quota_vincente if vincita_match > 0 else "-",
                            "Puntata (€)": round(puntata_per_match, 3),
                            "Incasso (€)": round(vincita_match, 2),
                            "Netto Match (€)": round(vincita_match - puntata_per_match, 3)
                        })

                    netto_sq = incasso_sq - euro_per_squadra
                    roi_sq = (netto_sq / euro_per_squadra) * 100.0
                    riepilogo_squadre.append({
                        "Squadra": sq,
                        "Campionato": df_sq["Campionato"].iloc[-1],
                        "Partite": len(df_sq),
                        "Esiti Centrati": vinte_sq,
                        "Budget Scommesso (€)": round(euro_per_squadra, 2),
                        "Incasso Lordo (€)": round(incasso_sq, 2),
                        "Utile / Perdita (€)": round(netto_sq, 2),
                        "ROI %": round(roi_sq, 1)
                    })

                df_riep_sq = pd.DataFrame(riepilogo_squadre).sort_values("Utile / Perdita (€)", ascending=False)
                df_giocate = pd.DataFrame(storico_giocate).sort_values("DataObj")

                incasso_totale = df_riep_sq["Incasso Lordo (€)"].sum()
                utile_totale = incasso_totale - budget_totale
                roi_totale = (utile_totale / budget_totale) * 100.0 if budget_totale > 0 else 0.0
                quote_vinte = [float(x) for x in df_giocate["Quota Bookmaker"] if x != "-"]
                quota_media_vinta = np.mean(quote_vinte) if quote_vinte else 0.0

                with sim_c2:
                    st.info(
                        f"**Budget Totale Simulato:** €{budget_totale:,.2f} ({len(squadre_scelte)} squadre × €{euro_per_squadra:,.2f}) | "
                        f"**Quota Media Centrata:** {quota_media_vinta:.2f}"
                    )

                sk1, sk2, sk3, sk4 = st.columns(4)
                sk1.metric("Totale Scommesso", f"€{budget_totale:,.2f}", f"{len(df_giocate)} partite")
                sk2.metric("Incasso Lordo", f"€{incasso_totale:,.2f}", f"{len(quote_vinte)} esiti presi")
                sk3.metric("Utile / Perdita Netta", f"€{utile_totale:+,.2f}", f"ROI: {roi_totale:+.1f}%")
                sk4.metric("Frequenza Uscita Flag", f"{(len(quote_vinte)/len(df_giocate)*100):.1f}%", f"Media quota: {quota_media_vinta:.2f}")

                # Curva andamento cassa nel tempo
                df_giocate["Saldo Progressivo (€)"] = budget_totale + df_giocate["Netto Match (€)"].cumsum()
                fig_cassa = go.Figure()
                fig_cassa.add_trace(go.Scatter(
                    x=df_giocate["DataObj"],
                    y=df_giocate["Saldo Progressivo (€)"],
                    mode="lines",
                    name="Saldo Cassa (€)",
                    line=dict(color="#00CC96", width=2)
                ))
                fig_cassa.add_hline(y=budget_totale, line_dash="dash", line_color="gray", annotation_text="Budget Iniziale")
                fig_cassa.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=20), yaxis_title="Saldo (€)")
                st.plotly_chart(fig_cassa, use_container_width=True)

                st.markdown("#### 🏆 Classifica Rendimento per Squadra")
                st.dataframe(df_riep_sq, use_container_width=True, hide_index=True)

                with st.expander("📋 Dettaglio Completo Partite e Risultati (gg/mm/aa)"):
                    st.dataframe(
                        df_giocate.drop(columns=["DataObj"]).iloc[::-1],
                        use_container_width=True,
                        hide_index=True
                    )
