import streamlit as st
import pandas as pd
import numpy as np
import json
import os
import base64
import requests
from datetime import datetime, date, timezone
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
    default_wallet = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "profitto_btc_scalp": 0.0,
        "volume_totale": 0.0,
        "commissioni_pagate": 0.0,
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
            for k, v in default_wallet.items():
                if k not in data:
                    data[k] = v
            return data
        except Exception:
            return default_wallet
    return default_wallet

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
        file_info = r.json()
        sha = file_info["sha"]
        content = json.loads(base64.b64decode(file_info["content"]).decode("utf-8"))

        custom = content.setdefault("coppie_custom", [])
        esiste = any(c.get("sym_a") == sym_a and c.get("sym_b") == sym_b for c in custom)
        if not esiste:
            custom.append({
                "sym_a": sym_a,
                "sym_b": sym_b,
                "soglia_z": float(soglia_z),
                "aggiunta_il": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M")
            })
            content.setdefault("log", []).insert(
                0,
                f"[{datetime.now(timezone.utc).strftime('%d/%m %H:%M')}] 🤖 Auto-attivata coppia da Backtest: {sym_a} vs {sym_b} (Z>={soglia_z})"
            )
            encoded = base64.b64encode(json.dumps(content, indent=2).encode("utf-8")).decode("utf-8")
            put_res = requests.put(
                url_file,
                headers=headers,
                json={
                    "message": f"Auto-attivazione coppia {sym_a}-{sym_b} da Backtest",
                    "content": encoded,
                    "sha": sha
                },
                timeout=10
            )
            if put_res.status_code not in (200, 201):
                return False, f"Errore salvataggio GitHub ({put_res.status_code})"

        # Avvia workflow GitHub Actions
        url_wf = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
        requests.post(url_wf, headers=headers, json={"ref": "main"}, timeout=10)
        return True, "Coppia attivata automaticamente e workflow avviato!"
    except Exception as e:
        return False, f"Errore connessione GitHub: {str(e)}"

col_title, col_btn = st.columns([5, 1])
with col_title:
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

# ==============================================================================
# TAB 1: LIVE PAPER BOT + CASSAFORTE PROFITTI
# ==============================================================================
with tab1:
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    profit_vault = float(wallet.get("profit_vault", 0.0))
    profit_btc = float(wallet.get("profitto_btc_scalp", 0.0))
    comm_tot = float(wallet.get("commissioni_pagate", 0.0))
    lotti_btc = wallet.get("btc_lotti", [])
    pos_aperte = wallet.get("posizioni_aperte", [])

    val_impegnato = sum(l.get("costo_usd", 0.0) for l in lotti_btc) + sum(p.get("allocazione", 0.0) for p in pos_aperte)
    patrimonio_tot = cap_disp + val_impegnato + profit_vault

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💼 Capitale Operativo", f"${cap_disp:,.2f}", f"Impegnato: ${val_impegnato:,.2f}")
    k2.metric("🏦 Cassaforte Profitti (Isolati)", f"${profit_vault:,.2f}", "100% Utili Protetti")
    k3.metric("⚡ Profitto Scalping BTC", f"${profit_btc:,.2f}", f"Lotti attivi: {len(lotti_btc)}")
    k4.metric("💎 Patrimonio Complessivo", f"${patrimonio_tot:,.2f}", f"Fee pagate: ${comm_tot:,.2f}")

    st.divider()

    # Sezione Scalper BTC
    st.subheader("⚡ Scalper BTC (Kraken Live)")
    if lotti_btc:
        df_btc = pd.DataFrame(lotti_btc)
        st.dataframe(df_btc, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC aperto in questo istante. Il bot aprirà il prossimo lotto al ciclo successivo.")

    # Grafico Spread Live 15m su Kraken
    st.subheader("📊 Monitoraggio Spread Live (15m - Kraken)")
    c_sel1, c_sel2 = st.columns(2)
    sym_chart_a = c_sel1.text_input("Simbolo A (Kraken)", value="SOL/USDT", key="chart_a")
    sym_chart_b = c_sel2.text_input("Simbolo B (Kraken)", value="NEAR/USDT", key="chart_b")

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
        min_len = min(len(dfa), len(dfb))
        dfa = dfa.iloc[-min_len:].reset_index(drop=True)
        dfb = dfb.iloc[-min_len:].reset_index(drop=True)
        ratio_o = dfa["o"] / dfb["o"]
        ratio_h = dfa["h"] / dfb["l"]
        ratio_l = dfa["l"] / dfb["h"]
        ratio_c = dfa["c"] / dfb["c"]
        z_series = (ratio_c - ratio_c.mean()) / (ratio_c.std() if ratio_c.std() > 0 else 1)

        m1, m2, m3 = st.columns(3)
        m1.metric(sym_chart_a, f"${dfa['c'].iloc[-1]:,.4f}")
        m2.metric(sym_chart_b, f"${dfb['c'].iloc[-1]:,.4f}")
        m3.metric("Z-Score Attuale", f"{z_series.iloc[-1]:+.2f}")

        fig_spread = go.Figure(data=[go.Candlestick(
            x=dfa["time"],
            open=(ratio_o - ratio_c.mean()) / ratio_c.std(),
            high=(ratio_h - ratio_c.mean()) / ratio_c.std(),
            low=(ratio_l - ratio_c.mean()) / ratio_c.std(),
            close=z_series,
            name="Z-Score Spread"
        )])
        fig_spread.update_layout(height=320, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=20, b=20))
        st.plotly_chart(fig_spread, use_container_width=True)
    except Exception as e:
        st.warning(f"Impossibile caricare il grafico live per {sym_chart_a} vs {sym_chart_b}: {e}")

    st.divider()

    col_open, col_lim = st.columns(2)
    with col_open:
        st.subheader("🟢 Posizioni Aperte")
        if pos_aperte:
            st.dataframe(pd.DataFrame(pos_aperte), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessuna posizione aperta al momento.")

    with col_lim:
        st.subheader("⏳ Ordini Limite in Attesa")
        ord_lim = wallet.get("ordini_limite", [])
        if ord_lim:
            st.dataframe(pd.DataFrame(ord_lim), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessun ordine limite in coda.")

    st.subheader("📜 Storico Operazioni Chiuse")
    chiusi = wallet.get("storico_chiusi", [])
    if chiusi:
        st.dataframe(pd.DataFrame(chiusi), use_container_width=True, hide_index=True)
    else:
        st.caption("Nessuna operazione ancora chiusa.")

    st.subheader("🗒️ Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    if log_puliti:
        for riga in log_puliti[:25]:
            st.text(riga)
    else:
        st.caption("Nessun log recente disponibile.")

# ==============================================================================
# TAB 2: BACKTEST STORICO SINGOLA COPPIA + AUTO-ATTIVAZIONE
# ==============================================================================
with tab2:
    st.subheader("🧪 Backtest Storico su Singola Coppia")
    b1, b2, b3 = st.columns([2, 2, 2])
    bt_a = b1.text_input("Asset A (es. GC=F, EURUSD=X)", value="GC=F", key="bt_a")
    bt_b = b2.text_input("Asset B (es. SI=F, GBPUSD=X)", value="SI=F", key="bt_b")
    bt_z = b3.slider("Soglia ingresso Z-Score", min_value=1.0, max_value=3.5, value=2.0, step=0.1)

    if st.button("Avvia Backtest"):
        with st.spinner("Scaricamento dati storici e calcolo cointegrazione..."):
            try:
                df_bt = yf.download([bt_a, bt_b], period="6mo", interval="1d", progress=False)["Close"].dropna()
                if bt_a not in df_bt.columns or bt_b not in df_bt.columns or len(df_bt) < 30:
                    st.error("Dati insufficienti per i ticker inseriti. Verifica i simboli Yahoo Finance.")
                else:
                    s_a = df_bt[bt_a]
                    s_b = df_bt[bt_b]
                    _, p_val, _ = coint(s_a, s_b)

                    ratio = s_a / s_b
                    zscore = (ratio - ratio.rolling(20).mean()) / ratio.rolling(20).std()
                    zscore = zscore.dropna()

                    trades = 0
                    wins = 0
                    in_pos = 0
                    for z in zscore:
                        if in_pos == 0:
                            if z > bt_z:
                                in_pos = -1
                            elif z < -bt_z:
                                in_pos = 1
                        elif in_pos == -1 and z <= 0.0:
                            trades += 1
                            wins += 1
                            in_pos = 0
                        elif in_pos == 1 and z >= 0.0:
                            trades += 1
                            wins += 1
                            in_pos = 0
                    if in_pos != 0:
                        trades += 1

                    win_rate = (wins / trades * 100.0) if trades > 0 else 0.0

                    r1, r2, r3 = st.columns(3)
                    r1.metric("P-Value Cointegrazione", f"{p_val:.4f}", "Cointegrata" if p_val < 0.05 else "Non cointegrata")
                    r2.metric("Trade Simulati (6 mesi)", f"{trades}")
                    r3.metric("Win Rate", f"{win_rate:.1f}%")

                    fig_bt = go.Figure()
                    fig_bt.add_trace(go.Scatter(x=zscore.index, y=zscore.values, mode="lines", name="Z-Score", line=dict(color="#4F46E5")))
                    fig_bt.add_hline(y=bt_z, line_dash="dash", line_color="red")
                    fig_bt.add_hline(y=-bt_z, line_dash="dash", line_color="red")
                    fig_bt.add_hline(y=0, line_dash="dot", line_color="gray")
                    fig_bt.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=20))
                    st.plotly_chart(fig_bt, use_container_width=True)

                    if p_val < 0.05 and win_rate >= 60.0 and trades >= 2:
                        ok, msg = salva_coppia_su_github(bt_a, bt_b, bt_z)
                        if ok:
                            st.success(f"🚀 Segnale Positivo rilevato! {msg}")
                        else:
                            st.info(f"✅ Segnale Positivo (p < 0.05 & Win Rate >= 60%). Nota attivazione remota: {msg}")
                    else:
                        st.warning("⚠️ Segnale non ancora idoneo per l'attivazione automatica (richiede P-Value < 0.05 e Win Rate >= 60%).")
            except Exception as e:
                st.error(f"Errore durante il backtest: {e}")

# ==============================================================================
# TAB 3: STATISTICHE RISULTATI ESATTI (10 SQUADRE / 10 CAMPIONATI / FINO AL 2026)
# ==============================================================================
with tab3:
    st.subheader("⚽ Storico Risultati Esatti (10 Squadre - 10 Campionati - Ultimi 5 Anni fino al 2026)")

    SQUADRE_CONFIG = {
        "Inter (Serie A - Italia)": ("Inter", "I1"),
        "Man City (Premier League - Inghilterra)": ("Man City", "E0"),
        "Real Madrid (La Liga - Spagna)": ("Real Madrid", "SP1"),
        "Bayern Munich (Bundesliga - Germania)": ("Bayern Munich", "D1"),
        "Paris SG (Ligue 1 - Francia)": ("Paris SG", "F1"),
        "PSV Eindhoven (Eredivisie - Olanda)": ("PSV Eindhoven", "N1"),
        "Benfica (Primeira Liga - Portogallo)": ("Benfica", "P1"),
        "Club Brugge (Pro League - Belgio)": ("Club Brugge", "B1"),
        "Galatasaray (Süper Lig - Turchia)": ("Galatasaray", "T1"),
        "Celtic (Premiership - Scozia)": ("Celtic", "SC0"),
    }

    # Quote medie storiche di riferimento per i risultati esatti selezionati
    QUOTE_RISULTATI = {
        "2:1": 8.50,
        "1:2": 9.50,
        "3:1": 13.00,
        "1:3": 15.00,
        "1:1": 6.50,
        "2:2": 14.00,
        "2:3": 26.00,
        "3:2": 24.00,
    }

    @st.cache_data(ttl=3600)
    def carica_storico_10_squadre():
        stagioni = ["2122", "2223", "2324", "2425", "2526", "2627"]
        righe = []
        for label_sq, (nome_csv, div_code) in SQUADRE_CONFIG.items():
            for stg in stagioni:
                url = f"https://www.football-data.co.uk/mmz4281/{stg}/{div_code}.csv"
                try:
                    df_s = pd.read_csv(url, on_bad_lines="skip")
                    if not {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(df_s.columns):
                        continue
                    df_s = df_s.dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
                    mask = (df_s["HomeTeam"].astype(str).str.strip() == nome_csv) | (
                        df_s["AwayTeam"].astype(str).str.strip() == nome_csv
                    )
                    sub = df_s[mask].copy()
                    for _, row in sub.iterrows():
                        d_str = str(row["Date"]).strip()
                        dt_parsed = None
                        for fmt in ("%d/%m/%Y", "%d/%m/%y"):
                            try:
                                dt_parsed = datetime.strptime(d_str, fmt).date()
                                break
                            except ValueError:
                                continue
                        if dt_parsed is None:
                            continue
                        gh = int(float(row["FTHG"]))
                        ga = int(float(row["FTAG"]))
                        ris_esatto = f"{gh}:{ga}"
                        righe.append({
                            "Data_dt": dt_parsed,
                            "Data": dt_parsed.strftime("%d/%m/%y"),
                            "Anno": dt_parsed.year,
                            "Stagione": f"20{stg[:2]}/20{stg[2:]}",
                            "Squadra_Label": label_sq,
                            "Squadra": nome_csv,
                            "Casa": str(row["HomeTeam"]).strip(),
                            "Trasferta": str(row["AwayTeam"]).strip(),
                            "Risultato": ris_esatto
                        })
                except Exception:
                    continue
        if not righe:
            return pd.DataFrame()
        df_all = pd.DataFrame(righe).sort_values("Data_dt", ascending=False).reset_index(drop=True)
        return df_all

    with st.spinner("Caricamento storico partite (2021 - 2026) delle 10 squadre..."):
        df_calcio = carica_storico_10_squadre()

    if df_calcio.empty:
        st.error("Impossibile scaricare al momento i CSV storici da football-data.co.uk. Riprova tra poco.")
    else:
        min_d = df_calcio["Data_dt"].min()
        max_d = df_calcio["Data_dt"].max()

        st.markdown("#### 📅 Filtro Calendario (`gg/mm/aa`) & Squadre")
        f_col1, f_col2, f_col3 = st.columns([1.2, 1.2, 2.6])
        data_da = f_col1.date_input(
            "Dal (gg/mm/aa)",
            value=min_d,
            min_value=min_d,
            max_value=max_d,
            format="DD/MM/YYYY"
        )
        data_a = f_col2.date_input(
            "Al (gg/mm/aa)",
            value=max_d,
            min_value=min_d,
            max_value=max_d,
            format="DD/MM/YYYY"
        )
        squadre_scelte = f_col3.multiselect(
            "Seleziona Squadre (10 Campionati)",
            options=list(SQUADRE_CONFIG.keys()),
            default=list(SQUADRE_CONFIG.keys())
        )

        st.markdown("#### ☑️ Flag Risultati Esatti da Simulare")
        risultati_disponibili = ["2:1", "1:2", "3:1", "1:3", "1:1", "2:2", "2:3", "3:2"]
        chk_cols = st.columns(8)
        risultati_attivi = []
        for idx, res_code in enumerate(risultati_disponibili):
            default_chk = True if res_code in ("2:1", "1:2") else False
            if chk_cols[idx].checkbox(res_code, value=default_chk, key=f"chk_res_{res_code}"):
                risultati_attivi.append(res_code)

        # Filtraggio dati
        df_filtrato = df_calcio[
            (df_calcio["Data_dt"] >= data_da)
            & (df_calcio["Data_dt"] <= data_a)
            & (df_calcio["Squadra_Label"].isin(squadre_scelte))
        ].sort_values("Data_dt", ascending=True).reset_index(drop=True)

        st.divider()

        if df_filtrato.empty:
            st.warning("Nessuna partita trovata nell'intervallo di date o per le squadre selezionate.")
        elif not risultati_attivi:
            st.warning("Spunta almeno un flag tra i risultati esatti (`2:1`, `1:2`, `3:1`, `1:3`, `1:1`, `2:2`, `2:3`, `3:2`) per avviare la simulazione sui 100 €.")
        else:
            BUDGET_TOTALE = 100.0
            n_partite = len(df_filtrato)
            n_esiti_flaggati = len(risultati_attivi)

            # Ripartizione equa dei 100€ totali su tutte le partite e gli esiti flaggati
            puntata_per_partita = BUDGET_TOTALE / n_partite
            puntata_per_singolo_esito = puntata_per_partita / n_esiti_flaggati

            saldo = BUDGET_TOTALE
            storico_saldo = []
            vincite_count = 0
            esiti_riga = []
            pnl_riga = []

            for _, match in df_filtrato.iterrows():
                ris = match["Risultato"]
                saldo -= puntata_per_partita
                incasso = 0.0
                if ris in risultati_attivi:
                    vincite_count += 1
                    quota = QUOTE_RISULTATI.get(ris, 9.0)
                    incasso = puntata_per_singolo_esito * quota
                    saldo += incasso
                    esiti_riga.append(f"✅ PRESO ({ris} @ {quota:.2f}x)")
                else:
                    esiti_riga.append(f"❌ {ris}")
                pnl_netto_match = incasso - puntata_per_partita
                pnl_riga.append(round(pnl_netto_match, 2))
                storico_saldo.append(round(saldo, 2))

            df_filtrato["Esito Simulazione"] = esiti_riga
            df_filtrato["P&L Partita (€)"] = pnl_riga
            df_filtrato["Saldo Progressivo (€)"] = storico_saldo

            utile_netto = saldo - BUDGET_TOTALE
            roi_pct = (utile_netto / BUDGET_TOTALE) * 100.0
            freq_pct = (vincite_count / n_partite) * 100.0

            s1, s2, s3, s4 = st.columns(4)
            s1.metric("💶 Budget Totale Scommesso", f"€ {BUDGET_TOTALE:,.2f}", f"€ {puntata_per_partita:.2f} / partita")
            s2.metric("🏆 Saldo Finale Simulato", f"€ {saldo:,.2f}", f"{utile_netto:+.2f} € ({roi_pct:+.1f}% ROI)")
            s3.metric("🎯 Partite Analizzate (fino al 2026)", f"{n_partite}", f"Dal {data_da.strftime('%d/%m/%y')} al {data_a.strftime('%d/%m/%y')}")
            s4.metric("✅ Risultati Centrati", f"{vincite_count} / {n_partite}", f"Frequenza: {freq_pct:.1f}%")

            fig_calcio = go.Figure()
            fig_calcio.add_trace(go.Scatter(
                x=df_filtrato["Data"],
                y=df_filtrato["Saldo Progressivo (€)"],
                mode="lines",
                name="Saldo (€)",
                line=dict(color="#10B981" if utile_netto >= 0 else "#EF4444", width=2.2)
            ))
            fig_calcio.add_hline(y=100.0, line_dash="dash", line_color="gray", annotation_text="Capitale Iniziale 100 €")
            fig_calcio.update_layout(
                height=310,
                margin=dict(l=10, r=10, t=25, b=20),
                xaxis_title="Data (gg/mm/aa)",
                yaxis_title="Saldo Simulato (€)"
            )
            st.plotly_chart(fig_calcio, use_container_width=True)

            # Riepilogo per singolo anno (incluso 2026)
            st.markdown("#### 📊 Distribuzione per Anno (2021 – 2026)")
            df_filtrato["Centrato"] = df_filtrato["Risultato"].isin(risultati_attivi)
            riepilogo_anni = (
                df_filtrato.groupby("Anno", as_index=False)
                .agg(
                    Partite=("Risultato", "count"),
                    Centrati=("Centrato", "sum"),
                    PnL_Netto_EUR=("P&L Partita (€)", "sum")
                )
                .sort_values("Anno", ascending=False)
            )
            riepilogo_anni["Frequenza (%)"] = (riepilogo_anni["Centrati"] / riepilogo_anni["Partite"] * 100).round(1)
            riepilogo_anni["PnL_Netto_EUR"] = riepilogo_anni["PnL_Netto_EUR"].round(2)
            st.dataframe(riepilogo_anni, use_container_width=True, hide_index=True)

            st.markdown("#### 📋 Dettaglio Partite Filtrate")
            colonne_vista = ["Data", "Stagione", "Squadra", "Casa", "Trasferta", "Risultato", "Esito Simulazione", "P&L Partita (€)", "Saldo Progressivo (€)"]
            st.dataframe(
                df_filtrato[colonne_vista].iloc[::-1],
                use_container_width=True,
                hide_index=True
            )
