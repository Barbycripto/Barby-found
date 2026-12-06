import streamlit as st
import json
import os
import base64
import requests
import pandas as pd
import numpy as np
import yfinance as yf
import ccxt
import plotly.graph_objects as go
from datetime import datetime, date
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint

st.set_page_config(page_title="Quant Multi-Asset Paper Bot & Calcio 2-1", page_icon="🎯", layout="wide")

WALLET_FILE = "paper_wallet.json"

def carica_wallet():
    default_data = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "btc_lotti": [],
        "btc_profitto_totale": 0.0,
        "btc_trades_chiusi": 0,
        "volume_totale": 0.0,
        "commissioni_tot": 0.0,
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "coppie_custom": [],
        "log": []
    }
    if os.path.exists(WALLET_FILE):
        try:
            with open(WALLET_FILE, "r") as f:
                data = json.load(f)
            for k, v in default_data.items():
                if k not in data:
                    data[k] = v
            return data
        except Exception:
            pass
    return default_data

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
        res_json = r.json()
        sha = res_json["sha"]
        contenuto_att = json.loads(base64.b64decode(res_json["content"]).decode("utf-8"))

        custom_list = contenuto_att.setdefault("coppie_custom", [])
        esistente = next((c for c in custom_list if c["sym_a"] == sym_a and c["sym_b"] == sym_b), None)
        if esistente:
            esistente["z_entry"] = float(soglia_z)
        else:
            custom_list.append({
                "sym_a": sym_a,
                "sym_b": sym_b,
                "z_entry": float(soglia_z),
                "aggiunta_il": datetime.utcnow().strftime("%d/%m %H:%M")
            })

        nuovo_b64 = base64.b64encode(json.dumps(contenuto_att, indent=2).encode("utf-8")).decode("utf-8")
        put_data = {
            "message": f"Auto-attivazione coppia positiva {sym_a} vs {sym_b}",
            "content": nuovo_b64,
            "sha": sha
        }
        r_put = requests.put(url_file, headers=headers, json=put_data, timeout=10)
        if r_put.status_code not in (200, 201):
            return False, f"Errore salvataggio GitHub ({r_put.status_code})"

        url_wf = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
        requests.post(url_wf, headers=headers, json={"ref": "main"}, timeout=10)
        return True, "Coppia salvata su GitHub e workflow bot avviato automaticamente!"
    except Exception as e:
        return False, str(e)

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

SQUADRE_10_CAMPIONATI = {
    "Inter (Serie A - Italia)": {"team": "Inter", "league": "I1"},
    "Man City (Premier League - Inghilterra)": {"team": "Man City", "league": "E0"},
    "Real Madrid (La Liga - Spagna)": {"team": "Real Madrid", "league": "SP1"},
    "Bayern Munich (Bundesliga - Germania)": {"team": "Bayern Munich", "league": "D1"},
    "Paris SG (Ligue 1 - Francia)": {"team": "Paris SG", "league": "F1"},
    "PSV Eindhoven (Eredivisie - Olanda)": {"team": "PSV Eindhoven", "league": "N1"},
    "Benfica (Primeira Liga - Portogallo)": {"team": "Benfica", "league": "P1"},
    "Club Brugge (Pro League - Belgio)": {"team": "Club Brugge", "league": "B1"},
    "Galatasaray (Süper Lig - Turchia)": {"team": "Galatasaray", "league": "T1"},
    "Celtic (Premiership - Scozia)": {"team": "Celtic", "league": "SC0"},
}

QUOTE_RIFERIMENTO_ESATTO = {
    "2:1": 8.50,
    "1:2": 9.00,
    "3:1": 13.00,
    "1:3": 14.00,
    "1:1": 6.50,
    "2:2": 13.50,
    "2:3": 26.00,
    "3:2": 24.00,
}

@st.cache_data(ttl=3600)
def carica_storico_5_anni_calcio():
    stagioni = ["2122", "2223", "2324", "2425", "2526"]
    righe_totali = []

    for label_sq, info in SQUADRE_10_CAMPIONATI.items():
        team = info["team"]
        league = info["league"]
        for stg in stagioni:
            url = f"https://www.football-data.co.uk/mmz4281/{stg}/{league}.csv"
            try:
                df = pd.read_csv(url, on_bad_lines="skip")
                if not {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(df.columns):
                    continue
                df = df.dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
                sub = df[(df["HomeTeam"] == team) | (df["AwayTeam"] == team)].copy()
                if sub.empty:
                    continue
                sub["Data_dt"] = pd.to_datetime(sub["Date"], dayfirst=True, errors="coerce")
                sub = sub.dropna(subset=["Data_dt"])
                for _, row in sub.iterrows():
                    hg = int(row["FTHG"])
                    ag = int(row["FTAG"])
                    risultato = f"{hg}:{ag}"
                    righe_totali.append({
                        "Data": row["Data_dt"].date(),
                        "Data_str": row["Data_dt"].strftime("%d/%m/%y"),
                        "Squadra_Focus": label_sq,
                        "Casa": row["HomeTeam"],
                        "Trasferta": row["AwayTeam"],
                        "Risultato": risultato,
                    })
            except Exception:
                continue

    if not righe_totali:
        return pd.DataFrame(columns=["Data", "Data_str", "Squadra_Focus", "Casa", "Trasferta", "Risultato"])

    res_df = pd.DataFrame(righe_totali).sort_values("Data").reset_index(drop=True)
    return res_df

col_tit, col_btn = st.columns([5, 1])
with col_tit:
    st.title("🎯 Quant Multi-Asset Paper Bot & Analisi Calcio 2-1")
with col_btn:
    st.write("")
    if st.button("🔄 Aggiorna Live"):
        st.cache_data.clear()
        st.rerun()

wallet = carica_wallet()

tab1, tab2, tab3 = st.tabs([
    "📈 Live Paper Bot (80 Coppie + BTC Scalper)",
    "🧪 Backtest Manuale Coppia",
    "⚽ Statistiche 2-1 + Fibonacci (Live & Storico)"
])

with tab1:
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    vault = float(wallet.get("profit_vault", 0.0))
    lotti_btc = wallet.get("btc_lotti", [])
    posizioni = wallet.get("posizioni_aperte", [])
    ordini_lim = wallet.get("ordini_limite", [])
    storico = wallet.get("storico_chiusi", [])

    val_btc_bloccato = sum(float(l.get("costo_usd", 0.0)) for l in lotti_btc)
    val_coppie_bloccato = sum(float(p.get("allocazione", 0.0)) for p in posizioni)
    patrimonio_operativo = cap_disp + val_btc_bloccato + val_coppie_bloccato
    patrimonio_complessivo = patrimonio_operativo + vault

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💼 Capitale Operativo", f"${patrimonio_operativo:,.2f}", f"Disp: ${cap_disp:,.2f}")
    k2.metric("🏦 Cassaforte Profitti (Isolati)", f"${vault:,.2f}", "100% Utili Protetti")
    k3.metric("⚡ Profitto Scalping BTC", f"${float(wallet.get('btc_profitto_totale', 0.0)):,.2f}", f"{wallet.get('btc_trades_chiusi', 0)} lotti chiusi")
    k4.metric("💎 Patrimonio Totale", f"${patrimonio_complessivo:,.2f}", f"Fee: ${float(wallet.get('commissioni_tot', 0.0)):,.2f}")

    st.divider()

    st.subheader("⚡ Modulo Scalper BTC (Lotti Attivi)")
    if lotti_btc:
        df_lotti = pd.DataFrame(lotti_btc)
        st.dataframe(df_lotti, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC aperto al momento. Il bot acquisterà automaticamente al prossimo ciclo.")

    st.divider()

    st.subheader("📊 Grafico Spread Live (15m - Kraken)")
    c_sel1, c_sel2 = st.columns(2)
    sym_a_ui = c_sel1.selectbox("Asset A", ["SOL/USDT", "ETH/USDT", "AVAX/USDT", "LINK/USDT", "ADA/USDT"], index=0)
    sym_b_ui = c_sel2.selectbox("Asset B", ["NEAR/USDT", "BTC/USDT", "DOT/USDT", "UNI/USDT", "ATOM/USDT"], index=0)

    try:
        dfa, dfb = carica_candele_coppia(sym_a_ui, sym_b_ui)
        min_len = min(len(dfa), len(dfb))
        dfa = dfa.iloc[-min_len:].reset_index(drop=True)
        dfb = dfb.iloc[-min_len:].reset_index(drop=True)

        ratio_o = dfa["o"] / dfb["o"]
        ratio_h = dfa["h"] / dfb["l"]
        ratio_l = dfa["l"] / dfb["h"]
        ratio_c = dfa["c"] / dfb["c"]

        mean_r = ratio_c.rolling(20, min_periods=5).mean().bfill()
        std_r = ratio_c.rolling(20, min_periods=5).std().replace(0, np.nan).bfill().fillna(1e-6)

        zo = (ratio_o - mean_r) / std_r
        zh = (ratio_h - mean_r) / std_r
        zl = (ratio_l - mean_r) / std_r
        zc = (ratio_c - mean_r) / std_r

        m1, m2, m3 = st.columns(3)
        m1.metric(sym_a_ui, f"${dfa['c'].iloc[-1]:,.4f}")
        m2.metric(sym_b_ui, f"${dfb['c'].iloc[-1]:,.4f}")
        m3.metric("Z-Score Attuale", f"{zc.iloc[-1]:+.2f}")

        fig = go.Figure(data=[go.Candlestick(
            x=dfa["time"],
            open=zo,
            high=zh,
            low=zl,
            close=zc,
            name="Z-Score Spread"
        )])
        fig.add_hline(y=2.0, line_dash="dash", line_color="red")
        fig.add_hline(y=-2.0, line_dash="dash", line_color="green")
        fig.add_hline(y=0.0, line_dash="dot", line_color="gray")
        fig.update_layout(height=360, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig, use_container_width=True)
    except Exception as e:
        st.warning(f"Dati candele temporaneamente non disponibili: {e}")

    st.divider()

    col_ap, col_lim = st.columns(2)
    with col_ap:
        st.subheader("🟢 Posizioni Aperte (Coppie)")
        if posizioni:
            st.dataframe(pd.DataFrame(posizioni), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessuna posizione aperta al momento.")

    with col_lim:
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

    st.subheader("🧾 Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    if log_puliti:
        for riga in log_puliti[:25]:
            st.text(riga)
    else:
        st.caption("Nessun log disponibile.")

with tab2:
    st.subheader("🧪 Backtest Storico su Singola Coppia")
    cb1, cb2, cb3 = st.columns([2, 2, 2])
    asset_a = cb1.text_input("Asset A (es. GC=F, EURUSD=X)", value="GC=F")
    asset_b = cb2.text_input("Asset B (es. SI=F, GBPUSD=X)", value="SI=F")
    soglia_z = cb3.slider("Soglia ingresso Z-Score", min_value=1.0, max_value=3.5, value=2.0, step=0.1)

    if st.button("Avvia Backtest"):
        with st.spinner("Scaricamento storico 6 mesi e calcolo cointegrazione..."):
            try:
                da = yf.download(asset_a, period="6mo", interval="1d", progress=False)
                db = yf.download(asset_b, period="6mo", interval="1d", progress=False)
                if da.empty or db.empty:
                    st.error("Impossibile scaricare i dati per uno dei ticker inseriti.")
                else:
                    sa = da["Close"].squeeze().dropna()
                    sb = db["Close"].squeeze().dropna()
                    df_bt = pd.DataFrame({"A": sa, "B": sb}).dropna()

                    _, pvalue, _ = coint(df_bt["A"], df_bt["B"])
                    model = sm.OLS(df_bt["A"], sm.add_constant(df_bt["B"])).fit()
                    hedge = model.params.iloc[1]
                    spread = df_bt["A"] - hedge * df_bt["B"]
                    zscore = (spread - spread.rolling(20).mean()) / spread.rolling(20).std()
                    zscore = zscore.dropna()

                    pos = 0
                    trades = []
                    entry_z = 0
                    for z in zscore:
                        if pos == 0:
                            if z >= soglia_z:
                                pos = -1
                                entry_z = z
                            elif z <= -soglia_z:
                                pos = 1
                                entry_z = z
                        elif pos == -1 and z <= 0.1:
                            trades.append(entry_z - z > 0)
                            pos = 0
                        elif pos == 1 and z >= -0.1:
                            trades.append(z - entry_z > 0)
                            pos = 0

                    n_trades = len(trades)
                    win_rate = (sum(trades) / n_trades * 100) if n_trades > 0 else 0.0

                    r1, r2, r3 = st.columns(3)
                    r1.metric("P-Value Cointegrazione", f"{pvalue:.4f}", "Cointegrata" if pvalue < 0.05 else "Non cointegrata")
                    r2.metric("Trade Simulati (6 mesi)", f"{n_trades}")
                    r3.metric("Win Rate", f"{win_rate:.1f}%")

                    if pvalue < 0.05 and win_rate >= 60.0 and n_trades >= 3:
                        ok, msg = salva_coppia_su_github(asset_a, asset_b, soglia_z)
                        if ok:
                            st.success(f"🚀 Segnale Positivo Rilevato! {msg}")
                        else:
                            st.info(f"✅ Segnale Positivo Rilevato (P-Value {pvalue:.4f}, Win Rate {win_rate:.1f}%). Nota auto-invio: {msg}")

                    fig_bt = go.Figure()
                    fig_bt.add_trace(go.Scatter(x=zscore.index, y=zscore.values, mode="lines", name="Z-Score", line=dict(color="#636EFA")))
                    fig_bt.add_hline(y=soglia_z, line_dash="dash", line_color="red")
                    fig_bt.add_hline(y=-soglia_z, line_dash="dash", line_color="green")
                    fig_bt.add_hline(y=0, line_dash="dot", line_color="gray")
                    fig_bt.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10))
                    st.plotly_chart(fig_bt, use_container_width=True)
            except Exception as e:
                st.error(f"Errore durante il backtest: {e}")

with tab3:
    st.subheader("⚽ Storico 5 Anni & Simulazione 100 € su Risultati Esatti (10 Campionati)")
    st.caption("Modulo statistico sincronizzato con gli ultimi 5 anni di 10 squadre di 10 campionati europei diversi.")

    with st.spinner("Caricamento storico 5 anni dei 10 campionati in corso..."):
        df_calcio = carica_storico_5_anni_calcio()

    if df_calcio.empty:
        st.warning("Impossibile scaricare i dati storici al momento. Riprova tra qualche istante.")
    else:
        min_data = df_calcio["Data"].min()
        max_data = df_calcio["Data"].max()

        st.markdown("#### 📅 Filtro Periodo (gg/mm/aa) & Squadre")
        col_d1, col_d2, col_sq = st.columns([1.2, 1.2, 2.6])
        data_inizio = col_d1.date_input(
            "Dal (gg/mm/aa)",
            value=min_data,
            min_value=min_data,
            max_value=max_data,
            format="DD/MM/YYYY"
        )
        data_fine = col_d2.date_input(
            "Al (gg/mm/aa)",
            value=max_data,
            min_value=min_data,
            max_value=max_data,
            format="DD/MM/YYYY"
        )
        squadre_scelte = col_sq.multiselect(
            "Squadre (10 campionati diversi)",
            options=list(SQUADRE_10_CAMPIONATI.keys()),
            default=list(SQUADRE_10_CAMPIONATI.keys())
        )

        st.markdown("#### 🎯 Seleziona Risultati Esatti da Giocare (Flag)")
        risultati_disponibili = ["2:1", "1:2", "3:1", "1:3", "1:1", "2:2", "2:3", "3:2"]
        cols_flag = st.columns(8)
        risultati_flaggati = []
        for idx, ris in enumerate(risultati_disponibili):
            default_chk = True if ris == "2:1" else False
            if cols_flag[idx].checkbox(f"{ris} (@{QUOTE_RIFERIMENTO_ESATTO[ris]:.1f})", value=default_chk, key=f"chk_{ris}"):
                risultati_flaggati.append(ris)

        st.divider()

        if data_inizio > data_fine:
            st.error("La data iniziale non può essere successiva alla data finale.")
        elif not squadre_scelte:
            st.warning("Seleziona almeno una squadra per avviare l'analisi.")
        elif not risultati_flaggati:
            st.warning("Spunta almeno un risultato esatto tra i flag sopra per simulare i 100 €.")
        else:
            df_filtrato = df_calcio[
                (df_calcio["Data"] >= data_inizio) &
                (df_calcio["Data"] <= data_fine) &
                (df_calcio["Squadra_Focus"].isin(squadre_scelte))
            ].copy().sort_values("Data").reset_index(drop=True)

            tot_partite = len(df_filtrato)
            if tot_partite == 0:
                st.info("Nessuna partita trovata nell'intervallo di date selezionato.")
            else:
                budget_totale = 100.0
                n_flag = len(risultati_flaggati)
                puntata_per_partita = budget_totale / tot_partite
                puntata_singolo_esito = puntata_per_partita / n_flag

                df_filtrato["Preso"] = df_filtrato["Risultato"].isin(risultati_flaggati)
                df_filtrato["Quota"] = df_filtrato["Risultato"].map(QUOTE_RIFERIMENTO_ESATTO).fillna(0.0)
                df_filtrato["Speso_EUR"] = round(puntata_per_partita, 4)
                df_filtrato["Vincita_EUR"] = np.where(
                    df_filtrato["Preso"],
                    puntata_singolo_esito * df_filtrato["Quota"],
                    0.0
                )
                df_filtrato["Netto_Partita"] = df_filtrato["Vincita_EUR"] - df_filtrato["Speso_EUR"]
                df_filtrato["Saldo_Simulato"] = budget_totale + df_filtrato["Netto_Partita"].cumsum()

                partite_vinte = int(df_filtrato["Preso"].sum())
                freq_uscita = (partite_vinte / tot_partite) * 100.0
                incasso_totale = float(df_filtrato["Vincita_EUR"].sum())
                saldo_finale = float(df_filtrato["Saldo_Simulato"].iloc[-1])
                profitto_netto = saldo_finale - budget_totale
                roi_pct = (profitto_netto / budget_totale) * 100.0

                s1, s2, s3, s4 = st.columns(4)
                s1.metric("⚽ Partite Analizzate", f"{tot_partite}", f"{partite_vinte} prese ({freq_uscita:.1f}%)")
                s2.metric("💶 Budget Totale Scommesso", f"€ {budget_totale:,.2f}", f"€ {puntata_per_partita:.2f} / partita")
                s3.metric("💰 Saldo Finale Simulato", f"€ {saldo_finale:,.2f}", f"{profitto_netto:+.2f} €")
                s4.metric("📈 ROI Periodo", f"{roi_pct:+.1f}%", f"Incasso lordo: € {incasso_totale:,.2f}")

                fig_calcio = go.Figure()
                fig_calcio.add_trace(go.Scatter(
                    x=df_filtrato["Data_str"],
                    y=df_filtrato["Saldo_Simulato"],
                    mode="lines",
                    name="Saldo (€)",
                    line=dict(color="#00CC96" if profitto_netto >= 0 else "#EF553B", width=2.5),
                    fill="tozeroy",
                    fillcolor="rgba(0, 204, 150, 0.12)" if profitto_netto >= 0 else "rgba(239, 85, 59, 0.12)"
                ))
                fig_calcio.add_hline(y=100.0, line_dash="dash", line_color="gray", annotation_text="Capitale Iniziale 100 €")
                fig_calcio.update_layout(
                    title="Andamento Saldo Simulato su 100 € Totali Scommessi",
                    height=330,
                    margin=dict(l=10, r=10, t=40, b=10),
                    xaxis_title="Data (gg/mm/aa)",
                    yaxis_title="Saldo (€)"
                )
                st.plotly_chart(fig_calcio, use_container_width=True)

                st.markdown("#### 📋 Dettaglio Storico Partite Filtrate")
                df_show = df_filtrato[["Data_str", "Squadra_Focus", "Casa", "Trasferta", "Risultato", "Preso", "Vincita_EUR"]].copy()
                df_show.columns = ["Data (gg/mm/aa)", "Squadra / Campionato", "Casa", "Trasferta", "Risultato", "Esito Centrato", "Vincita (€)"]
                df_show["Vincita (€)"] = df_show["Vincita (€)"].map(lambda x: f"€ {x:.2f}")
                st.dataframe(df_show.iloc[::-1], use_container_width=True, hide_index=True)
