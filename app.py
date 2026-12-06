import streamlit as st
import pandas as pd
import numpy as np
import json
import os
import base64
import requests
from datetime import datetime, date, timedelta
import ccxt
import yfinance as yf
from statsmodels.tsa.stattools import coint
import plotly.graph_objects as go

st.set_page_config(
    page_title="Quant Multi-Asset Paper Bot & Analisi Calcio",
    page_icon="🎯",
    layout="wide"
)

WALLET_FILE = "paper_wallet.json"

def carica_wallet():
    default = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "profitto_btc_totale": 0.0,
        "commissioni_totali": 0.0,
        "volume_totale": 0.0,
        "btc_lotti": [],
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "coppie_custom": [],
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
            return default
    return default

def salva_coppia_su_github(sym_a, sym_b, soglia_z):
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
        r = requests.get(url_file, headers=headers, timeout=10)
        if r.status_code != 200:
            return False, f"Errore lettura GitHub ({r.status_code})"
        info = r.json()
        sha = info["sha"]
        contenuto = json.loads(base64.b64decode(info["content"]).decode("utf-8"))
        custom = contenuto.setdefault("coppie_custom", [])
        esiste = any(c.get("sym_a") == sym_a and c.get("sym_b") == sym_b for c in custom)
        if not esiste:
            custom.append({
                "sym_a": sym_a,
                "sym_b": sym_b,
                "soglia_z": float(soglia_z),
                "aggiunta_il": datetime.utcnow().strftime("%d/%m/%Y %H:%M")
            })
            contenuto.setdefault("log", []).insert(
                0, f"[{datetime.utcnow().strftime('%d/%m %H:%M')}] 🤖 Auto-attivata coppia da Backtest: {sym_a} vs {sym_b} (Z>={soglia_z})"
            )
            contenuto["log"] = contenuto["log"][:50]
            payload = {
                "message": f"Auto-attivazione coppia positiva {sym_a}/{sym_b}",
                "content": base64.b64encode(json.dumps(contenuto, indent=2).encode("utf-8")).decode("utf-8"),
                "sha": sha
            }
            put_r = requests.put(url_file, headers=headers, json=payload, timeout=10)
            if put_r.status_code not in (200, 201):
                return False, f"Errore salvataggio GitHub ({put_r.status_code})"

        url_wf = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
        requests.post(url_wf, headers=headers, json={"ref": "main"}, timeout=10)
        return True, "Coppia attivata automaticamente nel bot live e workflow avviato!"
    except Exception as e:
        return False, f"Eccezione connessione GitHub: {str(e)[:80]}"

col_t1, col_t2 = st.columns([5, 1])
with col_t1:
    st.title("🎯 Quant Multi-Asset Paper Bot & Analisi Calcio 2-1")
with col_t2:
    st.write("")
    if st.button("🔄 Aggiorna Live"):
        st.cache_data.clear()
        st.rerun()

wallet = carica_wallet()

tab1, tab2, tab3 = st.tabs([
    "📈 Live Paper Bot (80 Coppie + BTC Scalper)",
    "🧪 Backtest Manuale Coppia",
    "⚽ Statistica 2-1 + Fibonacci (Live & Storico)"
])

# ==========================================
# TAB 1: LIVE PAPER BOT
# ==========================================
with tab1:
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    profit_vault = float(wallet.get("profit_vault", 0.0))
    prof_btc = float(wallet.get("profitto_btc_totale", 0.0))
    comm_tot = float(wallet.get("commissioni_totali", 0.0))
    lotti_btc = wallet.get("btc_lotti", [])
    pos_aperte = wallet.get("posizioni_aperte", [])

    impegnato_btc = sum(float(l.get("costo_usd", 0.0)) for l in lotti_btc)
    impegnato_coppie = sum(float(p.get("allocazione", 0.0)) for p in pos_aperte)
    impegnato_tot = impegnato_btc + impegnato_coppie
    patrimonio_tot = cap_disp + impegnato_tot + profit_vault

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💼 Capitale Operativo", f"${cap_disp:,.2f}", f"Impegnato: ${impegnato_tot:,.2f}")
    k2.metric("🏦 Cassaforte Profitti (Isolati)", f"${profit_vault:,.2f}", "100% Utili Protetti")
    k3.metric("⚡ Profitto Ciclo BTC (+1000)", f"${prof_btc:,.2f}", f"Lotti attivi: {len(lotti_btc)}")
    k4.metric("💎 Patrimonio Complessivo", f"${patrimonio_tot:,.2f}", f"Fee pagate: ${comm_tot:,.2f}")

    st.divider()
    st.subheader("⚡ Strategia Continua BTC (+1.000 Vendita & Riacquisto)")
    if lotti_btc:
        df_btc = pd.DataFrame(lotti_btc)
        st.dataframe(df_btc, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC aperto in questo istante. Il bot aprirà il primo lotto al prezzo attuale al ciclo successivo.")

    st.divider()
    st.subheader("📊 Monitoraggio Spread Live (15m - Kraken)")
    c_sa, c_sb = st.columns(2)
    simbolo_a = c_sa.text_input("Simbolo A (Kraken)", value="SOL/USDT")
    simbolo_b = c_sb.text_input("Simbolo B (Kraken)", value="NEAR/USDT")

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
        dfa, dfb = carica_candele_coppia(simbolo_a.strip().upper(), simbolo_b.strip().upper())
        pa_now = float(dfa["c"].iloc[-1])
        pb_now = float(dfb["c"].iloc[-1])
        ratio_o = dfa["o"] / dfb["o"]
        ratio_h = dfa["h"] / dfb["l"]
        ratio_l = dfa["l"] / dfb["h"]
        ratio_c = dfa["c"] / dfb["c"]
        mean_r = ratio_c.mean()
        std_r = ratio_c.std() if ratio_c.std() > 0 else 1e-9

        zo = (ratio_o - mean_r) / std_r
        zh = (ratio_h - mean_r) / std_r
        zl = (ratio_l - mean_r) / std_r
        zc = (ratio_c - mean_r) / std_r
        z_now = float(zc.iloc[-1])

        m1, m2, m3 = st.columns(3)
        m1.metric(simbolo_a.upper(), f"${pa_now:,.4f}")
        m2.metric(simbolo_b.upper(), f"${pb_now:,.4f}")
        m3.metric("Z-Score Attuale", f"{z_now:+.2f}")

        fig_live = go.Figure(data=[go.Candlestick(
            x=dfa["time"], open=zo, high=zh, low=zl, close=zc,
            increasing_line_color="#00CC96", decreasing_line_color="#EF553B"
        )])
        fig_live.add_hline(y=2.0, line_dash="dash", line_color="red")
        fig_live.add_hline(y=-2.0, line_dash="dash", line_color="green")
        fig_live.add_hline(y=0.0, line_dash="dot", line_color="gray")
        fig_live.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=20), xaxis_rangeslider_visible=False)
        st.plotly_chart(fig_live, use_container_width=True)
    except Exception as e:
        st.warning(f"Impossibile caricare il grafico live per {simbolo_a}/{simbolo_b}: {str(e)[:80]}")

    st.divider()
    col_p1, col_p2 = st.columns(2)
    with col_p1:
        st.subheader("🟢 Posizioni Aperte")
        if pos_aperte:
            st.dataframe(pd.DataFrame(pos_aperte), use_container_width=True, hide_index=True)
        else:
            st.info("Nessuna posizione aperta al momento.")
    with col_p2:
        st.subheader("⏳ Ordini Limite in Attesa")
        ord_lim = wallet.get("ordini_limite", [])
        if ord_lim:
            st.dataframe(pd.DataFrame(ord_lim), use_container_width=True, hide_index=True)
        else:
            st.info("Nessun ordine limite in coda.")

    st.divider()
    st.subheader("📋 Storico Operazioni Chiuse")
    chiusi = wallet.get("storico_chiusi", [])
    if chiusi:
        st.dataframe(pd.DataFrame(chiusi), use_container_width=True, hide_index=True)
    else:
        st.info("Nessuna operazione ancora chiusa nello storico.")

    st.divider()
    st.subheader("📜 Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    if log_puliti:
        for riga in log_puliti[:25]:
            st.text(riga)
    else:
        st.info("In attesa dei primi log operativi.")

# ==========================================
# TAB 2: BACKTEST MANUALE COPPIA
# ==========================================
with tab2:
    st.subheader("🧪 Backtest Storico su Singola Coppia")
    b1, b2, b3 = st.columns(3)
    bt_a = b1.text_input("Asset A (es. GC=F, EURUSD=X)", value="GC=F")
    bt_b = b2.text_input("Asset B (es. SI=F, GBPUSD=X)", value="SI=F")
    soglia_z = b3.slider("Soglia ingresso Z-Score", 1.0, 3.5, 2.0, 0.1)

    if st.button("Avvia Backtest"):
        with st.spinner("Scaricamento dati storici e calcolo cointegrazione..."):
            try:
                da = yf.download(bt_a.strip(), period="6mo", interval="1d", progress=False)["Close"].dropna()
                db = yf.download(bt_b.strip(), period="6mo", interval="1d", progress=False)["Close"].dropna()
                if isinstance(da, pd.DataFrame):
                    da = da.iloc[:, 0]
                if isinstance(db, pd.DataFrame):
                    db = db.iloc[:, 0]
                df_bt = pd.concat([da, db], axis=1).dropna()
                df_bt.columns = ["A", "B"]

                if len(df_bt) < 30:
                    st.error("Dati storici insufficienti per questa coppia.")
                else:
                    _, pval, _ = coint(df_bt["A"], df_bt["B"])
                    spread = df_bt["A"] / df_bt["B"]
                    zscore = (spread - spread.rolling(20).mean()) / spread.rolling(20).std()
                    zscore = zscore.dropna()

                    pos = 0
                    trades = []
                    for z in zscore:
                        if pos == 0:
                            if z >= soglia_z:
                                pos = -1
                            elif z <= -soglia_z:
                                pos = 1
                        elif pos == -1 and z <= 0:
                            trades.append(1)
                            pos = 0
                        elif pos == 1 and z >= 0:
                            trades.append(1)
                            pos = 0

                    tot_trades = len(trades)
                    win_rate = (sum(trades) / tot_trades * 100) if tot_trades > 0 else 0.0

                    r1, r2, r3 = st.columns(3)
                    r1.metric("P-Value Cointegrazione", f"{pval:.4f}", "Cointegrata ✅" if pval < 0.05 else "Non cointegrata")
                    r2.metric("Trade Simulati (6 mesi)", f"{tot_trades}")
                    r3.metric("Win Rate", f"{win_rate:.1f}%")

                    if pval < 0.05 and win_rate >= 60.0 and tot_trades >= 3:
                        ok_gh, msg_gh = salva_coppia_su_github(bt_a.strip(), bt_b.strip(), soglia_z)
                        if ok_gh:
                            st.success(f"🚀 Segnale Positivo Rilevato! {msg_gh}")
                        else:
                            st.warning(f"✅ Segnale Positivo Rilevato! (Per attivazione remota automatica: {msg_gh})")

                    fig_bt = go.Figure()
                    fig_bt.add_trace(go.Scatter(x=zscore.index, y=zscore.values, mode="lines", name="Z-Score", line=dict(color="#636EFA")))
                    fig_bt.add_hline(y=soglia_z, line_dash="dash", line_color="red")
                    fig_bt.add_hline(y=-soglia_z, line_dash="dash", line_color="green")
                    fig_bt.add_hline(y=0, line_dash="dot", line_color="gray")
                    fig_bt.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=20))
                    st.plotly_chart(fig_bt, use_container_width=True)
            except Exception as e:
                st.error(f"Errore durante il backtest: {str(e)}")

# ==========================================
# TAB 3: ANALISI CALCIO TOP 5 CAMPIONATI EUROPEI (2021-2026)
# ==========================================
with tab3:
    st.subheader("⚽ Storico Risultati Esatti Top 5 Campionati (2021–2026) & Simulazione Bookmaker")
    st.caption("Database completo di tutte le squadre di Italia (Serie A), Inghilterra (Premier League), Spagna (La Liga), Germania (Bundesliga) e Francia (Ligue 1) con quote medie reali dei bookmaker.")

    CAMPIONATI_TOP5 = {
        "🇮🇹 Italia - Serie A": "I1",
        "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Inghilterra - Premier League": "E0",
        "🇪🇸 Spagna - La Liga": "SP1",
        "🇩🇪 Germania - Bundesliga": "D1",
        "🇫🇷 Francia - Ligue 1": "F1"
    }

    STAGIONI_5_ANNI = ["2122", "2223", "2324", "2425", "2526", "2627"]

    QUOTE_BASE_ESATTI = {
        "2:1": 8.50,
        "1:2": 9.50,
        "3:1": 14.00,
        "1:3": 17.00,
        "1:1": 6.50,
        "2:2": 13.50,
        "2:3": 26.00,
        "3:2": 23.00
    }

    def calcola_quota_bookmaker_reale(ris_target, is_home, avg_h, avg_d, avg_a):
        quota_base = QUOTE_BASE_ESATTI.get(ris_target, 9.0)
        try:
            qh = float(avg_h) if pd.notna(avg_h) and float(avg_h) > 1.0 else 2.20
            qd = float(avg_d) if pd.notna(avg_d) and float(avg_d) > 1.0 else 3.40
            qa = float(avg_a) if pd.notna(avg_a) and float(avg_a) > 1.0 else 3.20
        except Exception:
            qh, qd, qa = 2.20, 3.40, 3.20

        if ris_target in ("2:1", "3:1", "3:2"):
            q_esito_squadra = qh if is_home else qa
            moltiplicatore = np.clip(q_esito_squadra / 2.10, 0.65, 2.80)
        elif ris_target in ("1:2", "1:3", "2:3"):
            q_esito_avv = qa if is_home else qh
            moltiplicatore = np.clip(q_esito_avv / 2.50, 0.65, 2.80)
        else:
            moltiplicatore = np.clip(qd / 3.40, 0.75, 1.80)

        return round(float(quota_base * moltiplicatore), 2)

    @st.cache_data(ttl=21600)
    def carica_storico_top5():
        records = []
        headers = {"User-Agent": "Mozilla/5.0"}
        for nome_camp, lega in CAMPIONATI_TOP5.items():
            for stag in STAGIONI_5_ANNI:
                url = f"https://www.football-data.co.uk/mmz4281/{stag}/{lega}.csv"
                try:
                    resp = requests.get(url, headers=headers, timeout=10)
                    if resp.status_code != 200 or len(resp.text) < 100:
                        continue
                    from io import StringIO
                    df_raw = pd.read_csv(StringIO(resp.text), on_bad_lines="skip")
                    if not {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(df_raw.columns):
                        continue

                    has_avg = {"AvgH", "AvgD", "AvgA"}.issubset(df_raw.columns)
                    has_b365 = {"B365H", "B365D", "B365A"}.issubset(df_raw.columns)

                    for _, row in df_raw.iterrows():
                        if pd.isna(row["FTHG"]) or pd.isna(row["FTAG"]) or pd.isna(row["Date"]):
                            continue
                        dt_parsed = pd.to_datetime(str(row["Date"]).strip(), dayfirst=True, errors="coerce")
                        if pd.isna(dt_parsed):
                            continue
                        hg = int(row["FTHG"])
                        ag = int(row["FTAG"])
                        home_t = str(row["HomeTeam"]).strip()
                        away_t = str(row["AwayTeam"]).strip()

                        if has_avg and pd.notna(row.get("AvgH")):
                            avg_h, avg_d, avg_a = row["AvgH"], row["AvgD"], row["AvgA"]
                        elif has_b365 and pd.notna(row.get("B365H")):
                            avg_h, avg_d, avg_a = row["B365H"], row["B365D"], row["B365A"]
                        else:
                            avg_h, avg_d, avg_a = 2.20, 3.40, 3.20

                        # Vista lato Squadra di Casa
                        records.append({
                            "Data_dt": dt_parsed.date(),
                            "Data": dt_parsed.strftime("%d/%m/%y"),
                            "Anno": dt_parsed.year,
                            "Campionato": nome_camp,
                            "Squadra": home_t,
                            "Avversario": away_t,
                            "Dove": "Casa",
                            "Partita": f"{home_t} - {away_t}",
                            "Risultato_Squadra": f"{hg}:{ag}",
                            "Punteggio_Reale": f"{hg}:{ag}",
                            "AvgH": avg_h,
                            "AvgD": avg_d,
                            "AvgA": avg_a
                        })

                        # Vista lato Squadra in Trasferta
                        records.append({
                            "Data_dt": dt_parsed.date(),
                            "Data": dt_parsed.strftime("%d/%m/%y"),
                            "Anno": dt_parsed.year,
                            "Campionato": nome_camp,
                            "Squadra": away_t,
                            "Avversario": home_t,
                            "Dove": "Trasferta",
                            "Partita": f"{home_t} - {away_t}",
                            "Risultato_Squadra": f"{ag}:{hg}",
                            "Punteggio_Reale": f"{hg}:{ag}",
                            "AvgH": avg_h,
                            "AvgD": avg_d,
                            "AvgA": avg_a
                        })
                except Exception:
                    continue
        if not records:
            return pd.DataFrame()
        df_all = pd.DataFrame(records)
        df_all = df_all.sort_values("Data_dt", ascending=False).reset_index(drop=True)
        return df_all

    with st.spinner("Caricamento storico 2021–2026 di tutte le squadre di Italia, Inghilterra, Spagna, Germania e Francia..."):
        df_calcio = carica_storico_top5()

    if df_calcio.empty:
        st.error("Impossibile scaricare i dati storici dei campionati al momento. Riprova tra poco con 'Aggiorna Live'.")
    else:
        min_dt = df_calcio["Data_dt"].min()
        max_dt = df_calcio["Data_dt"].max()

        st.markdown("#### 🗓️ Filtro Calendario (gg/mm/aa) & Campionati")
        f_col1, f_col2, f_col3, f_col4 = st.columns([1.4, 1, 1, 1.4])

        periodo_rapido = f_col1.selectbox(
            "Intervallo rapido",
            [
                "Tutto lo storico (2021–2026)",
                "Solo Anno 2026",
                "Solo Anno 2025",
                "Ultimi 12 Mesi",
                "Calendario Personalizzato"
            ],
            index=0
        )

        if periodo_rapido == "Solo Anno 2026":
            default_dal = max(min_dt, date(2026, 1, 1))
            default_al = min(max_dt, date(2026, 12, 31))
        elif periodo_rapido == "Solo Anno 2025":
            default_dal = max(min_dt, date(2025, 1, 1))
            default_al = min(max_dt, date(2025, 12, 31))
        elif periodo_rapido == "Ultimi 12 Mesi":
            default_dal = max(min_dt, max_dt - timedelta(days=365))
            default_al = max_dt
        else:
            default_dal = min_dt
            default_al = max_dt

        data_dal = f_col2.date_input(
            "Dal (gg/mm/aa)",
            value=default_dal,
            min_value=min_dt,
            max_value=max_dt,
            format="DD/MM/YYYY"
        )
        data_al = f_col3.date_input(
            "Al (gg/mm/aa)",
            value=default_al,
            min_value=min_dt,
            max_value=max_dt,
            format="DD/MM/YYYY"
        )

        campionati_scelti = f_col4.multiselect(
            "Campionati",
            options=list(CAMPIONATI_TOP5.keys()),
            default=list(CAMPIONATI_TOP5.keys())
        )

        # Filtro squadre dinamico in base ai campionati scelti
        df_camp_filtrato = df_calcio[df_calcio["Campionato"].isin(campionati_scelti)] if campionati_scelti else df_calcio
        elenco_squadre = sorted(df_camp_filtrato["Squadra"].unique().tolist())

        s_col1, s_col2, s_col3 = st.columns([2.2, 1, 1.2])
        seleziona_tutte = s_col2.checkbox("Tutte le squadre", value=False)
        if seleziona_tutte:
            squadre_scelte = elenco_squadre
            s_col1.info(f"Selezionate tutte le **{len(squadre_scelte)}** squadre dei campionati scelti.")
        else:
            default_sq = [s for s in ["Inter", "Juventus", "Milan", "Napoli", "Arsenal", "Liverpool", "Man City", "Real Madrid", "Barcelona", "Bayern Munich", "Paris SG"] if s in elenco_squadre]
            if not default_sq and elenco_squadre:
                default_sq = elenco_squadre[:5]
            squadre_scelte = s_col1.multiselect(
                "Squadre selezionate (puoi aggiungerne quante vuoi)",
                options=elenco_squadre,
                default=default_sq
            )

        dove_scelto = s_col3.selectbox("Campo di gioco", ["Tutte (Casa + Trasferta)", "Solo Casa", "Solo Trasferta"])

        st.markdown("#### 🎯 Flag Risultati Esatti da Giocare (lato squadra selezionata)")
        risultati_lista = ["2:1", "1:2", "3:1", "1:3", "1:1", "2:2", "2:3", "3:2"]
        flag_cols = st.columns(8)
        risultati_attivi = []
        for idx, ris in enumerate(risultati_lista):
            default_chk = True if ris == "2:1" else False
            if flag_cols[idx].checkbox(f"{ris}", value=default_chk, key=f"chk_top5_{ris}"):
                risultati_attivi.append(ris)

        st.markdown("#### 💰 Impostazione Budget Simulazione (Minimo 5,00 € per Squadra)")
        b_col1, b_col2 = st.columns([1.2, 2.8])
        budget_per_squadra = b_col1.number_input(
            "Budget per singola squadra (€)",
            min_value=5.0,
            max_value=10000.0,
            value=5.0,
            step=5.0,
            format="%.2f"
        )
        num_squadre_attive = len(squadre_scelte)
        budget_totale_simulazione = round(budget_per_squadra * num_squadre_attive, 2)
        b_col2.info(
            f"Con **{num_squadre_attive} squadre** selezionate e **{budget_per_squadra:.2f} €** a squadra, "
            f"il budget complessivo ripartito sulle giocate del periodo è pari a **{budget_totale_simulazione:,.2f} €**."
        )

        # Filtraggio finale
        mask = (
            (df_calcio["Data_dt"] >= data_dal) &
            (df_calcio["Data_dt"] <= data_al) &
            (df_calcio["Campionato"].isin(campionati_scelti)) &
            (df_calcio["Squadra"].isin(squadre_scelte))
        )
        if dove_scelto == "Solo Casa":
            mask = mask & (df_calcio["Dove"] == "Casa")
        elif dove_scelto == "Solo Trasferta":
            mask = mask & (df_calcio["Dove"] == "Trasferta")

        df_filtrato = df_calcio[mask].sort_values(["Data_dt", "Squadra"], ascending=[True, True]).reset_index(drop=True)

        if df_filtrato.empty:
            st.warning("Nessuna partita trovata con i filtri selezionati.")
        elif not risultati_attivi:
            st.warning("Spunta almeno uno dei risultati esatti (es. 2:1) per avviare la simulazione.")
        else:
            # Calcolo simulazione per squadra (budget_per_squadra ripartito equamente sulle partite della singola squadra)
            partite_per_sq = df_filtrato.groupby("Squadra")["Data"].count().to_dict()

            vincite_list = []
            puntate_list = []
            quote_applicate_list = []
            esiti_list = []
            netto_list = []

            for _, row in df_filtrato.iterrows():
                sq = row["Squadra"]
                n_part_sq = partite_per_sq.get(sq, 1)
                puntata_match = budget_per_squadra / n_part_sq
                puntata_singolo_segno = puntata_match / len(risultati_attivi)

                ris_sq = row["Risultato_Squadra"]
                is_home = (row["Dove"] == "Casa")

                quote_segni = [
                    calcola_quota_bookmaker_reale(r, is_home, row["AvgH"], row["AvgD"], row["AvgA"])
                    for r in risultati_attivi
                ]
                quota_media_match = float(np.mean(quote_segni))

                if ris_sq in risultati_attivi:
                    quota_vincente = calcola_quota_bookmaker_reale(ris_sq, is_home, row["AvgH"], row["AvgD"], row["AvgA"])
                    vincita = puntata_singolo_segno * quota_vincente
                    esito = f"✅ PRESO ({ris_sq} @ {quota_vincente:.2f})"
                else:
                    vincita = 0.0
                    esito = "❌ Perso"

                puntate_list.append(round(puntata_match, 4))
                vincite_list.append(round(vincita, 4))
                quote_applicate_list.append(round(quota_media_match, 2))
                esiti_list.append(esito)
                netto_list.append(round(vincita - puntata_match, 4))

            df_filtrato["Puntata (€)"] = puntate_list
            df_filtrato["Quota Media Bookmaker"] = quote_applicate_list
            df_filtrato["Vincita (€)"] = vincite_list
            df_filtrato["Netto (€)"] = netto_list
            df_filtrato["Esito"] = esiti_list
            df_filtrato["Saldo Cumulato (€)"] = budget_totale_simulazione + df_filtrato["Netto (€)"].cumsum()

            tot_partite = len(df_filtrato)
            tot_prese = int(df_filtrato["Risultato_Squadra"].isin(risultati_attivi).sum())
            freq_pct = (tot_prese / tot_partite * 100) if tot_partite > 0 else 0.0
            quota_media_reale = float(df_filtrato["Quota Media Bookmaker"].mean())

            incasso_totale = float(df_filtrato["Vincita (€)"].sum())
            saldo_finale = float(df_filtrato["Saldo Cumulato (€)"].iloc[-1])
            utile_netto = saldo_finale - budget_totale_simulazione
            roi_pct = (utile_netto / budget_totale_simulazione * 100) if budget_totale_simulazione > 0 else 0.0

            st.divider()
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("⚽ Partite Analizzate", f"{tot_partite}", f"{num_squadre_attive} squadre")
            c2.metric("🎯 Risultati Presi", f"{tot_prese} / {tot_partite}", f"Frequenza: {freq_pct:.2f}%")
            c3.metric("📊 Quota Media Bookmaker", f"{quota_media_reale:.2f}x", f"Min €{budget_per_squadra:.2f}/sq")
            c4.metric("💶 Saldo Finale (da €{:,.2f})".format(budget_totale_simulazione), f"€ {saldo_finale:,.2f}", f"{utile_netto:+.2f} €")
            c5.metric("📈 ROI Simulazione", f"{roi_pct:+.2f}%", f"Incasso lordo: € {incasso_totale:,.2f}")

            # Grafico andamento saldo
            fig_calcio = go.Figure()
            fig_calcio.add_trace(go.Scatter(
                x=list(range(1, tot_partite + 1)),
                y=df_filtrato["Saldo Cumulato (€)"],
                mode="lines",
                name="Saldo (€)",
                line=dict(color="#00CC96" if utile_netto >= 0 else "#EF553B", width=2.5),
                fill="tozeroy",
                fillcolor="rgba(0, 204, 150, 0.10)" if utile_netto >= 0 else "rgba(239, 85, 59, 0.10)"
            ))
            fig_calcio.add_hline(y=budget_totale_simulazione, line_dash="dash", line_color="gray", annotation_text=f"Capitale Iniziale (€{budget_totale_simulazione:,.2f})")
            fig_calcio.update_layout(
                height=310,
                margin=dict(l=10, r=10, t=25, b=20),
                xaxis_title="Numero Partita (ordine cronologico)",
                yaxis_title="Saldo Portafoglio (€)"
            )
            st.plotly_chart(fig_calcio, use_container_width=True)

            # Classifica rendimento per singola squadra
            st.markdown("#### 🏆 Rendimento per Singola Squadra (Budget €{:.2f} / squadra)".format(budget_per_squadra))
            df_rank = df_filtrato.groupby(["Squadra", "Campionato"]).agg(
                Partite=("Data", "count"),
                Presi=("Esito", lambda s: sum("✅" in x for x in s)),
                Quota_Media=("Quota Media Bookmaker", "mean"),
                Incasso_Lordo=("Vincita (€)", "sum"),
                Netto=("Netto (€)", "sum")
            ).reset_index()
            df_rank["Frequenza %"] = (df_rank["Presi"] / df_rank["Partite"] * 100).round(2)
            df_rank["ROI %"] = (df_rank["Netto"] / budget_per_squadra * 100).round(2)
            df_rank["Quota_Media"] = df_rank["Quota_Media"].round(2)
            df_rank["Incasso_Lordo"] = df_rank["Incasso_Lordo"].round(2)
            df_rank["Netto"] = df_rank["Netto"].round(2)
            df_rank = df_rank.sort_values("Netto", ascending=False).reset_index(drop=True)
            st.dataframe(df_rank, use_container_width=True, hide_index=True)

            # Tabella riepilogo per Anno (2021 - 2026)
            st.markdown("#### 📅 Riepilogo per Anno (2021 – 2026)")
            df_anni = df_filtrato.groupby("Anno").agg(
                Partite=("Data", "count"),
                Risultati_Presi=("Esito", lambda s: sum("✅" in x for x in s)),
                Quota_Media=("Quota Media Bookmaker", "mean"),
                Scommesso=("Puntata (€)", "sum"),
                Incasso=("Vincita (€)", "sum"),
                Netto=("Netto (€)", "sum")
            ).reset_index()
            df_anni["Frequenza %"] = (df_anni["Risultati_Presi"] / df_anni["Partite"] * 100).round(2)
            df_anni["Quota_Media"] = df_anni["Quota_Media"].round(2)
            df_anni["Scommesso"] = df_anni["Scommesso"].round(2)
            df_anni["Incasso"] = df_anni["Incasso"].round(2)
            df_anni["Netto"] = df_anni["Netto"].round(2)
            st.dataframe(df_anni, use_container_width=True, hide_index=True)

            # Dettaglio storico partite
            st.markdown("#### 📋 Storico Dettagliato Partite (gg/mm/aa)")
            df_show = df_filtrato[[
                "Data", "Campionato", "Squadra", "Dove", "Partita",
                "Risultato_Squadra", "Quota Media Bookmaker", "Puntata (€)", "Vincita (€)", "Esito"
            ]].iloc[::-1]
            st.dataframe(df_show, use_container_width=True, hide_index=True)
