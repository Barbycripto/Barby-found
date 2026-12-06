import os
import json
import base64
from datetime import datetime, date, timedelta, timezone
import requests
import numpy as np
import pandas as pd
import streamlit as st
import ccxt
import yfinance as yf
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
import plotly.graph_objects as go

st.set_page_config(
    page_title="Barby Found | Quant Bot & Analisi Calcio",
    page_icon="📈",
    layout="wide"
)

WALLET_FILE = "paper_wallet.json"


def carica_wallet():
    default_wallet = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "btc_profitto_totale": 0.0,
        "volume_totale": 0.0,
        "commissioni_totali": 0.0,
        "btc_lotti": [],
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "coppie_custom": [],
        "storico_equity": [],
        "log": []
    }
    if os.path.exists(WALLET_FILE):
        try:
            with open(WALLET_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in default_wallet.items():
                if k not in data:
                    data[k] = v
            return data
        except Exception:
            return default_wallet
    return default_wallet


def salva_coppia_su_github(sym_a, sym_b, soglia_z, market_type):
    token = st.secrets.get("GITHUB_TOKEN", "")
    repo = st.secrets.get("GITHUB_REPO", "Barbycripto/Barby-found")
    if not token:
        return False, "GITHUB_TOKEN non configurato nei Secrets di Streamlit."

    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    url_file = f"https://api.github.com/repos/{repo}/contents/{WALLET_FILE}"
    try:
        r = requests.get(url_file, headers=headers, timeout=15)
        if r.status_code != 200:
            return False, f"Errore lettura GitHub ({r.status_code})"
        res_json = r.json()
        sha = res_json["sha"]
        contenuto = json.loads(base64.b64decode(res_json["content"]).decode("utf-8"))

        coppie_custom = contenuto.get("coppie_custom", [])
        nuova = {
            "sym_a": sym_a,
            "sym_b": sym_b,
            "soglia_z": float(soglia_z),
            "market": market_type,
            "aggiunta_il": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M")
        }
        esistente = [c for c in coppie_custom if c.get("sym_a") == sym_a and c.get("sym_b") == sym_b]
        if not esistente:
            coppie_custom.append(nuova)
            contenuto["coppie_custom"] = coppie_custom
            ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
            contenuto.setdefault("log", []).insert(
                0, f"[{ts}] 🤖 Auto-attivata coppia da Backtest: {sym_a} vs {sym_b} (Z={soglia_z})"
            )
            payload = {
                "message": f"Auto-attivazione coppia {sym_a}/{sym_b} da Backtest",
                "content": base64.b64encode(json.dumps(contenuto, indent=2).encode("utf-8")).decode("utf-8"),
                "sha": sha
            }
            put_r = requests.put(url_file, headers=headers, json=payload, timeout=15)
            if put_r.status_code not in (200, 201):
                return False, f"Errore salvataggio GitHub ({put_r.status_code})"

        url_wf = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
        requests.post(url_wf, headers=headers, json={"ref": "main"}, timeout=10)
        return True, "Coppia salvata su GitHub e bot avviato!"
    except Exception as e:
        return False, f"Errore connessione GitHub: {str(e)}"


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


@st.cache_data(ttl=180)
def calcola_radar_zscore():
    coppie_radar = [
        ("SOL/USDT", "NEAR/USDT"),
        ("AVAX/USDT", "DOT/USDT"),
        ("LINK/USDT", "DOT/USDT"),
        ("ADA/USDT", "XRP/USDT"),
        ("LINK/USDT", "UNI/USDT"),
        ("ETH/USDT", "SOL/USDT"),
        ("BTC/USDT", "ETH/USDT"),
        ("SOL/USDT", "AVAX/USDT")
    ]
    risultati = []
    try:
        ex = ccxt.kraken({"enableRateLimit": True})
        markets = ex.load_markets()
        cache_serie = {}
        for sa, sb in coppie_radar:
            for s in (sa, sb):
                if s not in cache_serie:
                    s_ok = s if s in markets else s.replace("/USDT", "/USD")
                    if s_ok in markets:
                        ohlcv = ex.fetch_ohlcv(s_ok, timeframe="15m", limit=60)
                        cache_serie[s] = np.array([x[4] for x in ohlcv], dtype=float)
            if sa in cache_serie and sb in cache_serie:
                pa = cache_serie[sa]
                pb = cache_serie[sb]
                n = min(len(pa), len(pb))
                if n >= 30:
                    pa, pb = pa[-n:], pb[-n:]
                    spread = np.log(pa) - np.log(pb)
                    std = np.std(spread)
                    z = float((spread[-1] - np.mean(spread)) / std) if std > 0 else 0.0
                    risultati.append({
                        "Coppia": f"{sa.replace('/USDT', '')}/{sb.replace('/USDT', '')}",
                        "Z-Score": round(z, 2)
                    })
    except Exception:
        pass
    return pd.DataFrame(risultati)


@st.cache_data(ttl=3600)
def carica_dati_calcio_top5():
    leghe = {
        "I1": "Italia (Serie A)",
        "E0": "Inghilterra (Premier League)",
        "SP1": "Spagna (La Liga)",
        "D1": "Germania (Bundesliga)",
        "F1": "Francia (Ligue 1)"
    }
    stagioni = ["2122", "2223", "2324", "2425", "2526", "2627"]
    frames = []
    for code, nome_lega in leghe.items():
        for stg in stagioni:
            url = f"https://www.football-data.co.uk/mmz4281/{stg}/{code}.csv"
            try:
                df = pd.read_csv(url, on_bad_lines="skip")
                if not {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(df.columns):
                    continue
                df = df.dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]).copy()
                df["Date_dt"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
                df = df.dropna(subset=["Date_dt"])
                df["FTHG"] = df["FTHG"].astype(int)
                df["FTAG"] = df["FTAG"].astype(int)
                df["Campionato"] = nome_lega
                df["Stagione"] = f"20{stg[:2]}/20{stg[2:]}"

                for col_q in ["AvgH", "AvgD", "AvgA", "B365H", "B365D", "B365A"]:
                    if col_q in df.columns:
                        df[col_q] = pd.to_numeric(df[col_q], errors="coerce")
                    else:
                        df[col_q] = np.nan

                df["Q_H"] = df["AvgH"].fillna(df["B365H"]).fillna(2.20)
                df["Q_D"] = df["AvgD"].fillna(df["B365D"]).fillna(3.40)
                df["Q_A"] = df["AvgA"].fillna(df["B365A"]).fillna(3.20)

                cols_keep = [
                    "Date_dt", "Campionato", "Stagione", "HomeTeam", "AwayTeam",
                    "FTHG", "FTAG", "Q_H", "Q_D", "Q_A"
                ]
                frames.append(df[cols_keep])
            except Exception:
                continue

    if not frames:
        return pd.DataFrame()
    tot = pd.concat(frames, ignore_index=True)
    tot = tot.sort_values("Date_dt").reset_index(drop=True)
    return tot


def calcola_quota_risultato_esatto(row, ris_target):
    qh, qd, qa = float(row["Q_H"]), float(row["Q_D"]), float(row["Q_A"])
    moltiplicatori = {
        "2:1": ("H", 4.10),
        "1:2": ("A", 4.25),
        "3:1": ("H", 6.50),
        "1:3": ("A", 6.80),
        "1:1": ("D", 2.15),
        "2:2": ("D", 4.40),
        "2:3": ("A", 9.50),
        "3:2": ("H", 9.20)
    }
    esito, mult = moltiplicatori.get(ris_target, ("D", 4.0))
    base_q = qh if esito == "H" else (qa if esito == "A" else qd)
    quota_stimata = round(max(4.50, min(65.0, base_q * mult)), 2)
    return quota_stimata


# --- HEADER ---
col_tit, col_btn = st.columns([5, 1])
with col_tit:
    st.title("📈 Barby Found — Quant Multi-Market & Analisi Calcio")
with col_btn:
    st.write("")
    if st.button("🔄 Aggiorna Live", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

wallet = carica_wallet()

tab1, tab2, tab3 = st.tabs([
    "📡 Portafoglio Bot Live",
    "🧪 Laboratorio & Backtest",
    "⚽ Analisi Storica Calcio (2021–2026)"
])

# ==============================================================================
# TAB 1: PORTAFOGLIO BOT LIVE
# ==============================================================================
with tab1:
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    profit_vault = float(wallet.get("profit_vault", 0.0))
    btc_lotti = wallet.get("btc_lotti", [])
    pos_aperte = wallet.get("posizioni_aperte", [])
    val_impegnato = sum(l.get("costo_usd", 0.0) for l in btc_lotti) + sum(p.get("allocazione", 0.0) for p in pos_aperte)
    patrimonio_operativo = cap_disp + val_impegnato

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💼 Capitale Operativo", f"${patrimonio_operativo:,.2f}", f"Disp: ${cap_disp:,.2f}")
    k2.metric("🏦 Cassaforte Profitti (Isolati)", f"${profit_vault:,.2f}", "100% Utili Protetti")
    k3.metric("₿ Profitto Scalper BTC", f"${float(wallet.get('btc_profitto_totale', 0.0)):,.2f}", f"{len(btc_lotti)} lotti attivi")
    k4.metric("📊 Volume & Commissioni", f"${float(wallet.get('volume_totale', 0.0)):,.0f}", f"Fee: ${float(wallet.get('commissioni_totali', 0.0)):,.2f}")

    st.divider()

    # Strategia Continua BTC (+1.000)
    st.subheader("₿ Strategia Continua BTC (+€1.000 Vendita & Riacquisto)")
    if btc_lotti:
        df_btc = pd.DataFrame(btc_lotti)
        st.dataframe(df_btc, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC attivo al momento. Al prossimo ciclo del bot verrà aperto automaticamente al prezzo di mercato.")

    st.divider()

    # Radar Live Z-Score + Grafico Candele 15m
    col_radar, col_candle = st.columns([1, 1.2])
    with col_radar:
        st.subheader("📡 Radar Live Z-Score (Top Coppie)")
        df_radar = calcola_radar_zscore()
        if not df_radar.empty:
            colori_bar = ["#00CC96" if z <= -1.75 else ("#EF553B" if z >= 1.75 else "#636EFA") for z in df_radar["Z-Score"]]
            fig_rad = go.Figure(go.Bar(
                x=df_radar["Z-Score"],
                y=df_radar["Coppia"],
                orientation="h",
                marker_color=colori_bar,
                text=df_radar["Z-Score"],
                textposition="auto"
            ))
            fig_rad.add_vline(x=-1.75, line_dash="dash", line_color="#00CC96", annotation_text="Long -1.75")
            fig_rad.add_vline(x=1.75, line_dash="dash", line_color="#EF553B", annotation_text="Short +1.75")
            fig_rad.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=20), xaxis_title="Z-Score Live")
            st.plotly_chart(fig_rad, use_container_width=True)
        else:
            st.warning("Radar Z-Score temporaneamente non disponibile.")

    with col_candle:
        st.subheader("🕯️ Grafico Spread Live 15m (Kraken)")
        c_sa, c_sb = st.columns(2)
        sel_a = c_sa.selectbox("Asset A", ["SOL/USDT", "ETH/USDT", "AVAX/USDT", "LINK/USDT", "ADA/USDT"], index=0)
        sel_b = c_sb.selectbox("Asset B", ["NEAR/USDT", "DOT/USDT", "XRP/USDT", "UNI/USDT", "SOL/USDT"], index=0)
        try:
            dfa, dfb = carica_candele_coppia(sel_a, sel_b)
            n = min(len(dfa), len(dfb))
            ratio = dfa["c"].iloc[-n:].values / dfb["c"].iloc[-n:].values
            z_live = (ratio[-1] - np.mean(ratio)) / np.std(ratio) if np.std(ratio) > 0 else 0.0
            st.caption(f"{sel_a}: ${dfa['c'].iloc[-1]:,.4f} | {sel_b}: ${dfb['c'].iloc[-1]:,.4f} | Z-Score: {z_live:+.2f}")
            fig_c = go.Figure(data=[go.Candlestick(
                x=dfa["time"], open=dfa["o"], high=dfa["h"], low=dfa["l"], close=dfa["c"], name=sel_a
            )])
            fig_c.update_layout(height=290, margin=dict(l=10, r=10, t=10, b=20), xaxis_rangeslider_visible=False)
            st.plotly_chart(fig_c, use_container_width=True)
        except Exception as e:
            st.error(f"Errore caricamento candele: {e}")

    st.divider()

    # Posizioni Aperte & Storico
    c_pos, c_sto = st.columns(2)
    with c_pos:
        st.subheader("🟢 Posizioni Aperte (Pairs Trading)")
        if pos_aperte:
            st.dataframe(pd.DataFrame(pos_aperte), use_container_width=True, hide_index=True)
        else:
            st.info("Nessuna posizione coppia aperta al momento.")

    with c_sto:
        st.subheader("📜 Storico Operazioni Chiuse")
        storico_chiusi = wallet.get("storico_chiusi", [])
        if storico_chiusi:
            st.dataframe(pd.DataFrame(storico_chiusi[-15:]), use_container_width=True, hide_index=True)
        else:
            st.info("Nessuna operazione chiusa registrata finora.")

    st.subheader("📜 Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    if log_puliti:
        for riga in log_puliti[:20]:
            st.text(riga)
    else:
        st.info("Nessun log recente.")


# ==============================================================================
# TAB 2: LABORATORIO & BACKTEST
# ==============================================================================
with tab2:
    st.subheader("🧪 Laboratorio & Backtest Pairs Trading (con Auto-Attivazione)")
    p1, p2, p3 = st.columns(3)
    mercato_bt = p1.selectbox("Mercato", ["Cripto 24/7 (Yahoo)", "Azioni / Commodity / Forex (Yahoo)"])
    if mercato_bt == "Cripto 24/7 (Yahoo)":
        tick_a = p2.text_input("Ticker Asset A", value="SOL-USD")
        tick_b = p3.text_input("Ticker Asset B", value="NEAR-USD")
    else:
        tick_a = p2.text_input("Ticker Asset A", value="EURUSD=X")
        tick_b = p3.text_input("Ticker Asset B", value="GBPUSD=X")

    p4, p5, p6, p7 = st.columns(4)
    periodo_bt = p4.selectbox("Periodo Storico", ["6mo", "1y", "2y", "3mo"], index=0)
    finestra_z = p5.number_input("Finestra Mobile", min_value=10, max_value=100, value=30)
    soglia_in = p6.number_input("Soglia Ingresso Z-Score", min_value=0.5, max_value=4.0, value=2.0, step=0.1)
    soglia_out = p7.number_input("Soglia Uscita Z-Score", min_value=0.0, max_value=1.5, value=0.2, step=0.1)

    comm_pct = st.slider("Commissione per Operazione (%)", 0.0, 0.5, 0.10, 0.02)

    if st.button("🚀 Avvia Backtest", type="primary"):
        with st.spinner("Scaricamento serie storiche e calcolo cointegrazione..."):
            try:
                da = yf.download(tick_a, period=periodo_bt, progress=False)
                db = yf.download(tick_b, period=periodo_bt, progress=False)
                if da.empty or db.empty:
                    st.error("Impossibile scaricare i dati per uno dei ticker inseriti.")
                else:
                    sa = da["Close"].squeeze().dropna()
                    sb = db["Close"].squeeze().dropna()
                    df_m = pd.DataFrame({"A": sa, "B": sb}).dropna()

                    if len(df_m) < finestra_z + 15:
                        st.warning("Storico insufficiente per la finestra selezionata.")
                    else:
                        _, p_val, _ = coint(np.log(df_m["A"]), np.log(df_m["B"]))
                        spread = np.log(df_m["A"]) - np.log(df_m["B"])
                        mean_s = spread.rolling(finestra_z).mean()
                        std_s = spread.rolling(finestra_z).std()
                        z_series = ((spread - mean_s) / std_s).dropna()
                        df_bt = df_m.loc[z_series.index].copy()
                        df_bt["Z"] = z_series

                        pos = 0
                        entry_spread = 0.0
                        equity = [1000.0]
                        trades = []
                        segnali_long_x, segnali_long_y = [], []
                        segnali_short_x, segnali_short_y = [], []

                        for idx, row in df_bt.iterrows():
                            z_val = row["Z"]
                            sp_val = np.log(row["A"]) - np.log(row["B"])
                            if pos == 0:
                                if z_val <= -soglia_in:
                                    pos = 1
                                    entry_spread = sp_val
                                    segnali_long_x.append(idx)
                                    segnali_long_y.append(z_val)
                                elif z_val >= soglia_in:
                                    pos = -1
                                    entry_spread = sp_val
                                    segnali_short_x.append(idx)
                                    segnali_short_y.append(z_val)
                            elif pos == 1 and z_val >= -soglia_out:
                                ret = (sp_val - entry_spread) - (2 * comm_pct / 100.0)
                                trades.append(ret)
                                equity.append(equity[-1] * (1 + ret))
                                pos = 0
                            elif pos == -1 and z_val <= soglia_out:
                                ret = (entry_spread - sp_val) - (2 * comm_pct / 100.0)
                                trades.append(ret)
                                equity.append(equity[-1] * (1 + ret))
                                pos = 0
                            else:
                                equity.append(equity[-1])

                        eq_arr = np.array(equity)
                        rend_netto = ((eq_arr[-1] - 1000.0) / 1000.0) * 100.0
                        peaks = np.maximum.accumulate(eq_arr)
                        dd = np.min((eq_arr - peaks) / peaks) * 100.0
                        win_rate = (sum(1 for t in trades if t > 0) / len(trades) * 100.0) if trades else 0.0
                        sharpe = (np.mean(trades) / np.std(trades) * np.sqrt(252)) if len(trades) > 1 and np.std(trades) > 0 else 0.0

                        m1, m2, m3, m4, m5 = st.columns(5)
                        m1.metric("Rendimento Netto", f"{rend_netto:+.2f}%")
                        m2.metric("Win Rate", f"{win_rate:.1f}%", f"{len(trades)} cicli")
                        m3.metric("Max Drawdown", f"{dd:.2f}%")
                        m4.metric("Sharpe Ratio", f"{sharpe:.2f}")
                        m5.metric("Cointegrazione (p-val)", f"{p_val:.4f}", "Cointegrata" if p_val < 0.05 else "Non Coint.")

                        if p_val < 0.05 and win_rate >= 60.0 and len(trades) >= 2:
                            ok_gh, msg_gh = salva_coppia_su_github(tick_a, tick_b, soglia_in, mercato_bt)
                            if ok_gh:
                                st.success(f"✅ Segnale Statistico Positivo! {msg_gh}")
                            else:
                                st.info(f"✅ Segnale Statistico Positivo (p={p_val:.4f}, WR={win_rate:.1f}%). Nota GitHub: {msg_gh}")

                        g1, g2 = st.columns(2)
                        with g1:
                            fig_eq = go.Figure()
                            fig_eq.add_trace(go.Scatter(
                                y=eq_arr, mode="lines", name="Equity ($)",
                                line=dict(color="#00CC96", width=2.5), fill="tozeroy",
                                fillcolor="rgba(0,204,150,0.12)"
                            ))
                            fig_eq.update_layout(title="Curva dei Profitti ($)", height=320, margin=dict(l=10, r=10, t=35, b=20))
                            st.plotly_chart(fig_eq, use_container_width=True)

                        with g2:
                            fig_z = go.Figure()
                            fig_z.add_trace(go.Scatter(x=df_bt.index, y=df_bt["Z"], mode="lines", name="Z-Score", line=dict(color="#636EFA")))
                            fig_z.add_trace(go.Scatter(x=segnali_long_x, y=segnali_long_y, mode="markers", name="Long", marker=dict(symbol="triangle-up", size=10, color="#00CC96")))
                            fig_z.add_trace(go.Scatter(x=segnali_short_x, y=segnali_short_y, mode="markers", name="Short", marker=dict(symbol="triangle-down", size=10, color="#EF553B")))
                            fig_z.add_hline(y=soglia_in, line_dash="dash", line_color="#EF553B")
                            fig_z.add_hline(y=-soglia_in, line_dash="dash", line_color="#00CC96")
                            fig_z.update_layout(title="Andamento Z-Score e Segnali", height=320, margin=dict(l=10, r=10, t=35, b=20))
                            st.plotly_chart(fig_z, use_container_width=True)
            except Exception as e:
                st.error(f"Errore durante il backtest: {e}")


# ==============================================================================
# TAB 3: ANALISI STORICA CALCIO TOP 5 CAMPIONATI (2021-2026) + RITARDI + FIBONACCI
# ==============================================================================
with tab3:
    st.subheader("⚽ Analisi Storica Risultati Esatti, Ritardi & Progressione Fibonacci (2021–2026)")

    with st.spinner("Caricamento dati storici Top 5 Campionati Europei (Italia, Inghilterra, Spagna, Germania, Francia)..."):
        df_calcio = carica_dati_calcio_top5()

    if df_calcio.empty:
        st.error("Impossibile scaricare i dati calcistici al momento. Riprova tra qualche istante.")
    else:
        # Filtri Campionati e Squadre
        f_col1, f_col2 = st.columns([1.2, 2])
        campionati_disp = sorted(df_calcio["Campionato"].unique().tolist())
        sel_camp = f_col1.multiselect(
            "Seleziona Campionati",
            options=campionati_disp,
            default=campionati_disp
        )

        df_sub_camp = df_calcio[df_calcio["Campionato"].isin(sel_camp)] if sel_camp else df_calcio
        squadre_disp = sorted(set(df_sub_camp["HomeTeam"]).union(set(df_sub_camp["AwayTeam"])))

        tutte_sq = f_col2.checkbox("Seleziona TUTTE le squadre dei campionati scelti", value=False)
        default_sq = [s for s in ["Inter", "Man City", "Real Madrid", "Bayern Munich", "Paris SG"] if s in squadre_disp]
        if tutte_sq:
            sel_squadre = squadre_disp
            st.caption(f"Selezionate tutte le **{len(sel_squadre)}** squadre disponibili.")
        else:
            sel_squadre = f_col2.multiselect(
                "Seleziona Squadre",
                options=squadre_disp,
                default=default_sq if default_sq else squadre_disp[:5]
            )

        # Filtri Calendario gg/mm/aa
        st.markdown("#### 📅 Filtro Periodo (Calendario gg/mm/aa)")
        min_dt = df_calcio["Date_dt"].min().date()
        max_dt = df_calcio["Date_dt"].max().date()

        cal1, cal2, cal3 = st.columns([1.4, 1, 1])
        preset_periodo = cal1.selectbox(
            "Intervallo Rapido",
            [
                "Tutto lo storico (2021–2026)",
                "Solo Anno 2026",
                "Solo Anno 2025",
                "Ultimi 12 Mesi",
                "Intervallo Personalizzato"
            ]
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

        data_da = cal2.date_input("Dal (gg/mm/aa)", value=d_start_def, min_value=min_dt, max_value=max_dt, format="DD/MM/YYYY")
        data_a = cal3.date_input("Al (gg/mm/aa)", value=d_end_def, min_value=min_dt, max_value=max_dt, format="DD/MM/YYYY")

        # 8 Flag Risultati Esatti
        st.markdown("#### 🎯 Risultati Esatti da Monitorare (Flag)")
        risultati_possibili = ["2:1", "1:2", "3:1", "1:3", "1:1", "2:2", "2:3", "3:2"]
        flag_cols = st.columns(8)
        risultati_scelti = []
        for i, res_str in enumerate(risultati_possibili):
            default_chk = res_str in ["2:1", "1:2", "1:1"]
            if flag_cols[i].checkbox(res_str, value=default_chk, key=f"chk_{res_str}"):
                risultati_scelti.append(res_str)

        if not sel_squadre:
            st.warning("Seleziona almeno una squadra per avviare l'analisi.")
        elif not risultati_scelti:
            st.warning("Spunta almeno un risultato esatto tra gli 8 flag disponibili.")
        else:
            df_periodo = df_sub_camp[
                (df_sub_camp["Date_dt"].dt.date >= data_da) &
                (df_sub_camp["Date_dt"].dt.date <= data_a)
            ].copy()

            # Calcolo Ritardi, Frequenze vs Probabilità Implicita Bookmaker & Riepilogo Annuale
            righe_ritardi = []
            righe_annuali = []

            for sq in sel_squadre:
                df_sq = df_periodo[(df_periodo["HomeTeam"] == sq) | (df_periodo["AwayTeam"] == sq)].sort_values("Date_dt").copy()
                if df_sq.empty:
                    continue

                # Risultato dal punto di vista della squadra (Casa/Trasferta) o assoluto del match
                df_sq["Risultato_Match"] = df_sq["FTHG"].astype(str) + ":" + df_sq["FTAG"].astype(str)
                df_sq["Anno"] = df_sq["Date_dt"].dt.year
                df_sq["Centrato"] = df_sq["Risultato_Match"].isin(risultati_scelti)

                # Calcolo ritardi su risultati spuntati
                tot_partite = len(df_sq)
                uscite = int(df_sq["Centrato"].sum())
                freq_reale = (uscite / tot_partite) * 100.0 if tot_partite > 0 else 0.0

                # Ritardo attuale, massimo e medio
                ritardo_corrente = 0
                serie_ritardi = []
                ultima_data_uscita = "Mai nel periodo"
                for _, r_m in df_sq.iterrows():
                    if r_m["Centrato"]:
                        serie_ritardi.append(ritardo_corrente)
                        ritardo_corrente = 0
                        ultima_data_uscita = r_m["Date_dt"].strftime("%d/%m/%y")
                    else:
                        ritardo_corrente += 1
                tutti_ritardi = serie_ritardi + [ritardo_corrente]
                ritardo_max = max(tutti_ritardi) if tutti_ritardi else 0
                ritardo_med = round(float(np.mean(tutti_ritardi)), 1) if tutti_ritardi else 0.0
                pressione = round(ritardo_corrente / ritardo_med, 2) if ritardo_med > 0 else 0.0

                # Quota media bookmaker e probabilità implicita
                quote_match = []
                for _, r_m in df_sq.iterrows():
                    # Se sono spuntati più risultati, quota combinata (Dutching equo)
                    inv_sum = sum(1.0 / calcola_quota_risultato_esatto(r_m, rc) for rc in risultati_scelti)
                    q_comb = (1.0 / inv_sum) if inv_sum > 0 else 5.0
                    quote_match.append(q_comb)
                quota_media_sq = round(float(np.mean(quote_match)), 2) if quote_match else 0.0
                prob_implicita = round((1.0 / quota_media_sq) * 100.0, 2) if quota_media_sq > 0 else 0.0
                scostamento_pct = round(freq_reale - prob_implicita, 2)

                righe_ritardi.append({
                    "Squadra": sq,
                    "Campionato": df_sq["Campionato"].iloc[0],
                    "Partite": tot_partite,
                    "Uscite": uscite,
                    "Freq. Storica %": round(freq_reale, 2),
                    "Prob. Implicita Bookmaker %": prob_implicita,
                    "Scostamento %": scostamento_pct,
                    "Quota Media Comb.": quota_media_sq,
                    "Ritardo Attuale": ritardo_corrente,
                    "Ritardo Medio": ritardo_med,
                    "Ritardo Max": ritardo_max,
                    "Indice Pressione": pressione,
                    "Ultima Uscita": ultima_data_uscita
                })

                # Dettaglio per singolo anno (2021-2026)
                for anno, grp in df_sq.groupby("Anno"):
                    rec_anno = {
                        "Squadra": sq,
                        "Anno": int(anno),
                        "Partite": len(grp),
                        "Totale Centrati": int(grp["Centrato"].sum()),
                        "Freq %": round(grp["Centrato"].mean() * 100.0, 1)
                    }
                    for rc in risultati_scelti:
                        rec_anno[rc] = int((grp["Risultato_Match"] == rc).sum())
                    righe_annuali.append(rec_anno)

            df_rit = pd.DataFrame(righe_ritardi)
            df_ann = pd.DataFrame(righe_annuali)

            if df_rit.empty:
                st.warning("Nessuna partita trovata per le squadre e l'intervallo di date selezionati.")
            else:
                st.divider()
                st.markdown("### ⏱️ Analisi Ritardi & Confronto Probabilità Bookmaker (2021–2026)")

                rk1, rk2, rk3 = st.columns(3)
                top_rit = df_rit.sort_values("Ritardo Attuale", ascending=False).iloc[0]
                top_press = df_rit.sort_values("Indice Pressione", ascending=False).iloc[0]
                rk1.metric("🔥 Maggior Ritardo Attuale", f"{top_rit['Squadra']} ({top_rit['Ritardo Attuale']} gare)", f"Max storico: {top_rit['Ritardo Max']}")
                rk2.metric("⚡ Massima Pressione (Attuale/Medio)", f"{top_press['Squadra']} ({top_press['Indice Pressione']}x)", f"Media: {top_press['Ritardo Medio']} gare")
                rk3.metric("📊 Frequenza Media Gruppi Selezionati", f"{df_rit['Freq. Storica %'].mean():.2f}%", f"Implicita Bookmaker: {df_rit['Prob. Implicita Bookmaker %'].mean():.2f}%")

                st.dataframe(
                    df_rit.sort_values("Ritardo Attuale", ascending=False),
                    use_container_width=True,
                    hide_index=True
                )

                fig_rit = go.Figure()
                df_rit_top = df_rit.sort_values("Ritardo Attuale", ascending=False).head(15)
                fig_rit.add_trace(go.Bar(x=df_rit_top["Squadra"], y=df_rit_top["Ritardo Attuale"], name="Ritardo Attuale", marker_color="#EF553B"))
                fig_rit.add_trace(go.Bar(x=df_rit_top["Squadra"], y=df_rit_top["Ritardo Max"], name="Ritardo Max Storico", marker_color="#636EFA"))
                fig_rit.update_layout(barmode="group", title="Confronto Ritardo Attuale vs Ritardo Massimo Storico", height=320, margin=dict(l=10, r=10, t=35, b=20))
                st.plotly_chart(fig_rit, use_container_width=True)

                # Tabella Storica Anno per Anno (2021 - 2026)
                st.markdown("### 📆 Storico Dettagliato per Anno (2021–2026)")
                if not df_ann.empty:
                    st.dataframe(df_ann.sort_values(["Anno", "Squadra"], ascending=[False, True]), use_container_width=True, hide_index=True)

                st.divider()

                # Simulazione Fibonacci da 1€ con Protezione Bankroll
                st.markdown("### 🌀 Simulazione Progressione Fibonacci (Puntata Iniziale 1,00 € a Squadra)")
                fib_c1, fib_c2, fib_c3 = st.columns(3)
                puntata_iniziale = fib_c1.number_input("Puntata Iniziale per Squadra (€)", min_value=1.0, max_value=100.0, value=1.0, step=1.0)
                max_step_fib = fib_c2.slider("Tetto Massimo Step Fibonacci (Stop-Loss Ciclo)", min_value=3, max_value=15, value=8)
                bankroll_max_sq = fib_c3.number_input("Bankroll Massimo Protetto per Squadra (€)", min_value=5.0, max_value=5000.0, value=100.0, step=5.0)

                def seq_fibonacci(n):
                    seq = [1, 1]
                    while len(seq) < n:
                        seq.append(seq[-1] + seq[-2])
                    return seq

                fib_multipliers = seq_fibonacci(max_step_fib)
                risultati_fib = []
                curva_globale = []

                for sq in sel_squadre:
                    df_sq = df_periodo[(df_periodo["HomeTeam"] == sq) | (df_periodo["AwayTeam"] == sq)].sort_values("Date_dt").copy()
                    if df_sq.empty:
                        continue
                    df_sq["Risultato_Match"] = df_sq["FTHG"].astype(str) + ":" + df_sq["FTAG"].astype(str)
                    df_sq["Centrato"] = df_sq["Risultato_Match"].isin(risultati_scelti)

                    step_idx = 0
                    tot_scommesso = 0.0
                    tot_vinto = 0.0
                    picco_esposizione = 0.0
                    esposizione_ciclo = 0.0
                    stop_bankroll = 0

                    for _, r_m in df_sq.iterrows():
                        puntata = puntata_iniziale * fib_multipliers[step_idx]
                        if (esposizione_ciclo + puntata) > bankroll_max_sq:
                            step_idx = 0
                            esposizione_ciclo = 0.0
                            stop_bankroll += 1
                            puntata = puntata_iniziale * fib_multipliers[0]

                        inv_sum = sum(1.0 / calcola_quota_risultato_esatto(r_m, rc) for rc in risultati_scelti)
                        quota_eff = (1.0 / inv_sum) if inv_sum > 0 else 5.0

                        tot_scommesso += puntata
                        esposizione_ciclo += puntata
                        if esposizione_ciclo > picco_esposizione:
                            picco_esposizione = esposizione_ciclo

                        if r_m["Centrato"]:
                            vincita = puntata * quota_eff
                            tot_vinto += vincita
                            step_idx = 0
                            esposizione_ciclo = 0.0
                        else:
                            if step_idx + 1 < max_step_fib:
                                step_idx += 1
                            else:
                                step_idx = 0
                                esposizione_ciclo = 0.0

                        curva_globale.append({
                            "Data": r_m["Date_dt"],
                            "PnL_Gara": (puntata * quota_eff - puntata) if r_m["Centrato"] else -puntata
                        })

                    utile_netto = tot_vinto - tot_scommesso
                    roi_sq = (utile_netto / tot_scommesso * 100.0) if tot_scommesso > 0 else 0.0
                    risultati_fib.append({
                        "Squadra": sq,
                        "Gare Giocate": len(df_sq),
                        "Picco Esposizione (€)": round(picco_esposizione, 2),
                        "Stop Bankroll": stop_bankroll,
                        "Totale Scommesso (€)": round(tot_scommesso, 2),
                        "Totale Incassato (€)": round(tot_vinto, 2),
                        "Utile Netto (€)": round(utile_netto, 2),
                        "ROI %": round(roi_sq, 2)
                    })

                df_fib_res = pd.DataFrame(risultati_fib)
                if not df_fib_res.empty:
                    fk1, fk2, fk3, fk4 = st.columns(4)
                    tot_bet_all = df_fib_res["Totale Scommesso (€)"].sum()
                    tot_win_all = df_fib_res["Totale Incassato (€)"].sum()
                    net_all = tot_win_all - tot_bet_all
                    roi_all = (net_all / tot_bet_all * 100.0) if tot_bet_all > 0 else 0.0

                    fk1.metric("Totale Scommesso", f"€{tot_bet_all:,.2f}")
                    fk2.metric("Totale Incassato", f"€{tot_win_all:,.2f}")
                    fk3.metric("Utile / Perdita Netto", f"€{net_all:+,.2f}")
                    fk4.metric("ROI Complessivo", f"{roi_all:+.2f}%")

                    st.dataframe(df_fib_res.sort_values("Utile Netto (€)", ascending=False), use_container_width=True, hide_index=True)

                    if curva_globale:
                        df_cg = pd.DataFrame(curva_globale).groupby("Data", as_index=False)["PnL_Gara"].sum().sort_values("Data")
                        df_cg["Saldo Cumulato (€)"] = df_cg["PnL_Gara"].cumsum()
                        fig_fib = go.Figure()
                        fig_fib.add_trace(go.Scatter(
                            x=df_cg["Data"], y=df_cg["Saldo Cumulato (€)"],
                            mode="lines", name="Saldo Cumulato (€)",
                            line=dict(color="#00CC96", width=2.2), fill="tozeroy",
                            fillcolor="rgba(0,204,150,0.12)"
                        ))
                        fig_fib.update_layout(title="Andamento Saldo Cumulato Progressione Fibonacci (€)", height=320, margin=dict(l=10, r=10, t=35, b=20))
                        st.plotly_chart(fig_fib, use_container_width=True)
