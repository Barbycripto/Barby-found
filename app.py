import json
import os
import ccxt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.tsa.stattools import coint
import yfinance as yf
from datetime import date, datetime

st.set_page_config(page_title="BarbyFound Quant Lab", layout="wide")
st.title("📈 BarbyFound Quant & Auto-Bot Lab")

tab1, tab2, tab3 = st.tabs([
    "🤖 Portafoglio Bot Live",
    "📊 Laboratorio & Backtest",
    "⚽ Analisi Storica 2-1 & Fibonacci",
])

with tab1:
    col_head1, col_head2 = st.columns([3, 1])
    with col_head1:
        st.subheader("🤖 Stato Portafoglio Virtuale Automatizzato")
    with col_head2:
        if st.button("🔄 Aggiorna Live"):
            st.cache_data.clear()
            st.rerun()

    wallet_path = "paper_wallet.json"
    if os.path.exists(wallet_path):
        with open(wallet_path, "r") as f:
            wallet = json.load(f)

        cap_init = wallet.get("capitale_iniziale", 10000.0)
        liq = wallet.get("liquidita", 10000.0)
        aperte = wallet.get("posizioni_aperte", [])
        pendenti = wallet.get("ordini_pendenti", [])
        chiusi = wallet.get("storico_chiusi", [])
        logs = wallet.get("log", [])
        ultimo_agg = wallet.get("ultimo_aggiornamento", "N/D")
        vol_tot = wallet.get("volume_scambiato_usd", 0.0)
        btc_ops = wallet.get("btc_scalp_completate", wallet.get("btc_ops_completate", 0))
        btc_pnl = wallet.get("btc_scalp_pnl", wallet.get("btc_pnl_totale", 0.0))
        btc_lotti = wallet.get("btc_scalp_lotti", wallet.get("btc_lotti_aperti", []))

        valore_aperte = sum(p.get("valore_usd", 0) * 2 for p in aperte) + sum(
            l.get("valore_usd", 0) for l in btc_lotti
        )
        patrimonio_tot = liq + valore_aperte
        var_pct = ((patrimonio_tot / cap_init) - 1) * 100

        if vol_tot >= 5_000_000:
            livello_vip, comm_att = "Istituzionale ECN", "0,0025%"
        elif vol_tot >= 1_000_000:
            livello_vip, comm_att = "VIP 3", "0,010%"
        elif vol_tot >= 250_000:
            livello_vip, comm_att = "VIP 2", "0,030%"
        elif vol_tot >= 50_000:
            livello_vip, comm_att = "VIP 1", "0,060%"
        else:
            livello_vip, comm_att = "Base", "0,100%"

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Patrimonio Totale", f"${patrimonio_tot:,.2f}", f"{var_pct:+.2f}%")
        c2.metric("Liquidità Disponibile", f"${liq:,.2f}")
        c3.metric("Livello VIP (Maker)", livello_vip, f"Comm: {comm_att}")
        c4.metric("Volume Generato", f"${vol_tot:,.0f}")
        st.caption(f"⏱️ Ultimo controllo automatico: **{ultimo_agg}**")

        st.markdown("---")
        st.subheader("⚡ Scalper BTC Live (Obiettivo 1.000 Operazioni a +0,10%)")
        st.progress(min(btc_ops / 1000.0, 1.0))
        sb1, sb2, sb3 = st.columns(3)
        sb1.metric("Operazioni BTC Completate", f"{btc_ops} / 1.000")
        sb2.metric("Profitto Cumulato BTC", f"${btc_pnl:+.2f}")
        sb3.metric("Lotti BTC Attivi", f"{len(btc_lotti)} / 8")

        if btc_lotti:
            st.dataframe(pd.DataFrame(btc_lotti), use_container_width=True, hide_index=True)

        if aperte or pendenti:
            st.markdown("---")
            st.subheader("📌 Posizioni Pairs Trading & Ordini Limite")
            if aperte:
                st.write("**Posizioni Aperte:**")
                st.dataframe(pd.DataFrame(aperte), use_container_width=True, hide_index=True)
            if pendenti:
                st.write("**Ordini Pendenti:**")
                st.dataframe(pd.DataFrame(pendenti), use_container_width=True, hide_index=True)

        st.markdown("---")
        st.subheader("🕯️ Monitoraggio Tempo Reale Coppie (Candele 15m)")
        coppie_list = [
            ("SOL/USDT", "NEAR/USDT"),
            ("BTC/USDT", "ETH/USDT"),
            ("ETH/USDT", "SOL/USDT"),
            ("AVAX/USDT", "DOT/USDT"),
            ("LINK/USDT", "UNI/USDT"),
            ("ADA/USDT", "XRP/USDT"),
            ("ARB/USDT", "OP/USDT"),
            ("RENDER/USDT", "FET/USDT"),
        ]
        nomi_coppie = [f"{a} vs {b}" for a, b in coppie_list]
        scelta_coppia = st.selectbox("Scegli coppia da osservare live:", nomi_coppie)
        sym_a, sym_b = scelta_coppia.split(" vs ")

        @st.cache_data(ttl=120)
        def carica_candele_coppia(sa, sb):
            ex = ccxt.bybit({"enableRateLimit": True})
            ra = ex.fetch_ohlcv(sa, timeframe="15m", limit=60)
            rb = ex.fetch_ohlcv(sb, timeframe="15m", limit=60)
            dfa = pd.DataFrame(ra, columns=["ts", "o", "h", "l", "c", "v"])
            dfb = pd.DataFrame(rb, columns=["ts", "o", "h", "l", "c", "v"])
            dfa["time"] = pd.to_datetime(dfa["ts"], unit="ms")
            return dfa, dfb

        try:
            dfa, dfb = carica_candele_coppia(sym_a, sym_b)
            na_o = (dfa["o"] / dfa["c"].iloc[0]) * 100
            na_h = (dfa["h"] / dfa["c"].iloc[0]) * 100
            na_l = (dfa["l"] / dfa["c"].iloc[0]) * 100
            na_c = (dfa["c"] / dfa["c"].iloc[0]) * 100

            nb_o = (dfb["o"] / dfb["c"].iloc[0]) * 100
            nb_h = (dfb["h"] / dfb["c"].iloc[0]) * 100
            nb_l = (dfb["l"] / dfb["c"].iloc[0]) * 100
            nb_c = (dfb["c"] / dfb["c"].iloc[0]) * 100

            sp_c = na_c - nb_c
            sp_o = na_o - nb_o
            sp_h = np.maximum(sp_o, sp_c) + abs(na_h - na_l) * 0.25
            sp_l = np.minimum(sp_o, sp_c) - abs(nb_h - nb_l) * 0.25

            z_live = (sp_c.iloc[-1] - sp_c.rolling(48).mean().iloc[-1]) / sp_c.rolling(48).std().iloc[-1]
            _, p_live, _ = coint(dfa["c"], dfb["c"])

            m1, m2, m3 = st.columns(3)
            m1.metric(f"Prezzo {sym_a}", f"${dfa['c'].iloc[-1]:,.4f}")
            m2.metric(f"Prezzo {sym_b}", f"${dfb['c'].iloc[-1]:,.4f}")
            m3.metric("Z-Score Live", f"{z_live:+.2f}", f"p-val: {p_live:.3f}")

            fig_candle = go.Figure(
                data=[
                    go.Candlestick(
                        x=dfa["time"],
                        open=sp_o,
                        high=sp_h,
                        low=sp_l,
                        close=sp_c,
                        name="Spread (15m)",
                    )
                ]
            )
            fig_candle.update_layout(
                title=f"Andamento a Candele dello Spread: {scelta_coppia}",
                height=300,
                xaxis_rangeslider_visible=False,
                margin=dict(l=10, r=10, t=35, b=10),
            )
            st.plotly_chart(fig_candle, use_container_width=True)
        except Exception as e:
            st.info(f"Caricamento candele in corso... ({e})")

        st.markdown("---")
        st.subheader("📝 Ultimi Log del Bot")
        for riga in logs[:15]:
            st.text(riga)
    else:
        st.warning("Portafoglio non ancora inizializzato. Avvia il workflow su GitHub Actions.")

with tab2:
    with st.expander("⚙️ Apri / Chiudi Parametri di Simulazione", expanded=False):
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            mercato = st.radio("Seleziona Mercato", ["Criptovalute 24/7", "Azioni USA"], index=0)
            capitale = st.number_input("Capitale Simulato ($)", 100, 1000000, 1000, 100)
            ticker1 = st.text_input("Asset A", "ETH-USD").upper()
            ticker2 = st.text_input("Asset B", "SOL-USD").upper()
        with col_p2:
            periodo = st.selectbox("Periodo storico", ["6mo", "1y", "2y"], index=1)
            finestra = st.slider("Finestra Mobile", 10, 100, 30)
            soglia_ingresso = st.slider("Soglia Ingresso Z", 1.0, 3.0, 1.75, 0.1)
            soglia_uscita = st.slider("Soglia Uscita Z", 0.0, 1.0, 0.15, 0.05)

    @st.cache_data(ttl=3600)
    def scarica_dati_bt(t1, t2, per):
        return yf.download([t1, t2], period=per, progress=False)["Close"].dropna()

    try:
        df_bt = scarica_dati_bt(ticker1, ticker2, periodo)
        if not df_bt.empty and len(df_bt.columns) >= 2:
            _, p_value, _ = coint(df_bt[ticker1], df_bt[ticker2])
            st.info(f"Test Cointegrazione p-value: **{p_value:.4f}** (Valido se < 0.05)")
            norm_a = (df_bt[ticker1] / df_bt[ticker1].iloc[0]) * 100
            norm_b = (df_bt[ticker2] / df_bt[ticker2].iloc[0]) * 100
            spread = norm_a - norm_b
            z_s = (spread - spread.rolling(finestra).mean()) / spread.rolling(finestra).std()

            # Simulazione equity curve per metriche
            pos = 0
            entry_spread = 0.0
            equity = [capitale]
            trades_bt = 0
            for i in range(finestra, len(z_s)):
                z_val = z_s.iloc[i]
                sp_val = spread.iloc[i]
                if pd.isna(z_val):
                    equity.append(equity[-1])
                    continue
                if pos == 0:
                    if z_val > soglia_ingresso:
                        pos = -1
                        entry_spread = sp_val
                    elif z_val < -soglia_ingresso:
                        pos = 1
                        entry_spread = sp_val
                    equity.append(equity[-1])
                elif pos == -1 and z_val <= soglia_uscita:
                    pnl = ((entry_spread - sp_val) / 100.0) * (capitale * 0.5)
                    equity.append(equity[-1] + pnl)
                    pos = 0
                    trades_bt += 1
                elif pos == 1 and z_val >= -soglia_uscita:
                    pnl = ((sp_val - entry_spread) / 100.0) * (capitale * 0.5)
                    equity.append(equity[-1] + pnl)
                    pos = 0
                    trades_bt += 1
                else:
                    equity.append(equity[-1])

            eq_s = pd.Series(equity)
            ret_tot = ((eq_s.iloc[-1] / capitale) - 1) * 100
            max_dd = (((eq_s - eq_s.cummax()) / eq_s.cummax()).min()) * 100
            rets = eq_s.pct_change().dropna()
            sharpe = (rets.mean() / rets.std() * np.sqrt(252)) if len(rets) > 1 and rets.std() != 0 else 0.0

            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Rendimento Netto", f"{ret_tot:+.2f}%", f"${eq_s.iloc[-1] - capitale:+.2f}")
            b2.metric("Max Drawdown", f"{max_dd:.2f}%")
            b3.metric("Sharpe Ratio", f"{sharpe:.2f}")
            b4.metric("Operazioni Chiuse", f"{trades_bt}")

            fig_z = go.Figure()
            fig_z.add_trace(go.Scatter(x=df_bt.index, y=z_s, mode="lines", name="Z-Score"))
            fig_z.add_hline(y=soglia_ingresso, line_dash="dash", line_color="red")
            fig_z.add_hline(y=-soglia_ingresso, line_dash="dash", line_color="green")
            fig_z.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_z, use_container_width=True)
    except Exception as e:
        st.error(f"Errore backtest: {e}")

with tab3:
    col_t3_1, col_t3_2 = st.columns([3, 1])
    with col_t3_1:
        st.subheader("⚽ Monitoraggio Storico (2021–2026/27): Risultato Esatto 2-1")
    with col_t3_2:
        if st.button("🔄 Aggiorna Dati Calcio Oggi"):
            st.cache_data.clear()
            st.rerun()

    st.caption("Aggiornamento automatico ogni 24 ore da Football-Data.co.uk + Feed Live 2026/27.")

    campionati = {
        "Serie A (Italia)": "I1",
        "Premier League (Inghilterra)": "E0",
        "La Liga (Spagna)": "SP1",
        "Bundesliga (Germania)": "D1",
        "Ligue 1 (Francia)": "F1",
    }
    stagioni = ["2627", "2526", "2425", "2324", "2223", "2122"]

    def stima_quota_2_1(row, in_casa, quota_fallback):
        try:
            q_win = None
            if in_casa:
                for col in ["B365H", "AvgH", "PSH"]:
                    if col in row and pd.notna(row[col]) and float(row[col]) > 1.0:
                        q_win = float(row[col])
                        break
            else:
                for col in ["B365A", "AvgA", "PSA"]:
                    if col in row and pd.notna(row[col]) and float(row[col]) > 1.0:
                        q_win = float(row[col])
                        break
            if q_win is not None:
                if q_win <= 1.45:
                    return 8.50
                elif q_win <= 1.85:
                    return 8.25
                elif q_win <= 2.40:
                    return 8.75
                elif q_win <= 3.20:
                    return 9.50
                else:
                    return 11.50
        except Exception:
            pass
        return quota_fallback

    @st.cache_data(ttl=86400)
    def scarica_tutti_campionati():
        all_frames = []
        for nome_c, codice in campionati.items():
            frames_c = []
            for stg in stagioni:
                url = f"https://www.football-data.co.uk/mmz4281/{stg}/{codice}.csv"
                try:
                    d = pd.read_csv(url, encoding="latin1")
                    cols_keep = [c for c in ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "B365H", "B365A", "AvgH", "AvgA", "PSH", "PSA"] if c in d.columns]
                    if {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(cols_keep):
                        d = d[cols_keep].dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
                        d["Stagione"] = f"20{stg[:2]}/{stg[2:]}"
                        d["Campionato"] = nome_c
                        d["CodiceCamp"] = codice
                        frames_c.append(d)
                except Exception:
                    continue
            if frames_c:
                all_frames.append(pd.concat(frames_c, ignore_index=True))

        # Feed live 2026/27 per partite giocate nelle ultime 24-48 ore
        try:
            url_live = "https://raw.githubusercontent.com/oladeeayo/open-matchday/main/data/2026-27/results.csv"
            df_live = pd.read_csv(url_live)
            if {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "League"}.issubset(df_live.columns):
                mappa_league = {
                    "I1": "Serie A (Italia)", "Serie A": "Serie A (Italia)",
                    "E0": "Premier League (Inghilterra)", "Premier League": "Premier League (Inghilterra)",
                    "SP1": "La Liga (Spagna)", "La Liga": "La Liga (Spagna)",
                    "D1": "Bundesliga (Germania)", "Bundesliga": "Bundesliga (Germania)",
                    "F1": "Ligue 1 (Francia)", "Ligue 1": "Ligue 1 (Francia)",
                }
                df_live["Campionato"] = df_live["League"].map(mappa_league)
                df_live = df_live.dropna(subset=["Campionato", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
                df_live["Stagione"] = "2026/27"
                inv_camp = {v: k for k, v in campionati.items()}
                df_live["CodiceCamp"] = df_live["Campionato"].map(inv_camp)
                all_frames.append(df_live[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Stagione", "Campionato", "CodiceCamp"]])
        except Exception:
            pass

        if not all_frames:
            return pd.DataFrame()

        tot = pd.concat(all_frames, ignore_index=True)
        tot["Data_dt"] = pd.to_datetime(tot["Date"], dayfirst=True, errors="coerce")
        tot = tot.dropna(subset=["Data_dt"])
        tot["chiave_uniq"] = (
            tot["Data_dt"].dt.strftime("%Y-%m-%d")
            + "_" + tot["HomeTeam"].str.strip().str.lower()
            + "_" + tot["AwayTeam"].str.strip().str.lower()
        )
        tot = tot.drop_duplicates(subset=["chiave_uniq"], keep="first").drop(columns=["chiave_uniq"])
        return tot.sort_values("Data_dt").reset_index(drop=True)

    df_tutti = scarica_tutti_campionati()

    if df_tutti.empty:
        st.warning("Impossibile scaricare i dati storici al momento. Riprova tra poco.")
    else:
        ultima_data_db = df_tutti["Data_dt"].max().strftime("%d/%m/%Y")
        st.info(f"📅 Archivio storico aggiornato fino al: **{ultima_data_db}** (Auto-refresh ogni 24h)")

        # ==============================================================================
        # SEZIONE 1: SIMULATORE MULTI-CAMPIONATO CON DATA DA CALENDARIO (40€ SU 8 SQUADRE)
        # ==============================================================================
        st.markdown("### 🗓️ Simulatore Giocata Multi-Campionato su Data da Calendario")
        st.caption("Seleziona una data passata dal calendario (es. domenica 29/11/2026 o qualsiasi turno passato) per simulare una giocata distribuita su più campionati.")

        sc1, sc2, sc3, sc4 = st.columns(4)
        with sc1:
            data_min = df_tutti["Data_dt"].min().date()
            data_max = df_tutti["Data_dt"].max().date()
            default_date = date(2026, 11, 29) if data_min <= date(2026, 11, 29) <= data_max else data_max
            data_scelta = st.date_input(
                "📅 Scegli la data della giornata:",
                value=default_date,
                min_value=data_min,
                max_value=data_max,
            )
        with sc2:
            budget_totale = st.number_input("💶 Budget Totale Giocata (€)", 8.0, 2000.0, 40.0, 4.0)
        with sc3:
            num_squadre_sim = st.slider("🎯 Numero Squadre da Giocare", 2, 12, 8)
        with sc4:
            criterio_selezione = st.selectbox(
                "Criterio Scelta Squadre",
                [
                    "Top Ritardo Storico (1-2 per campionato)",
                    "Solo Squadre di Casa (più probabile 2-1)",
                    "Casuale Bilanciato tra Campionati",
                ],
                index=0,
            )

        partite_giorno = df_tutti[df_tutti["Data_dt"].dt.date == data_scelta].copy()

        if partite_giorno.empty:
            date_vicini = df_tutti[
                (df_tutti["Data_dt"].dt.date >= (pd.Timestamp(data_scelta) - pd.Timedelta(days=3)).date())
                & (df_tutti["Data_dt"].dt.date <= (pd.Timestamp(data_scelta) + pd.Timedelta(days=3)).date())
            ]["Data_dt"].dt.strftime("%d/%m/%Y").unique().tolist()
            suggerimenti = ", ".join(date_vicini[:6]) if date_vicini else "nessuna partita in questa settimana"
            st.warning(f"Nessuna partita registrata esattamente il **{data_scelta.strftime('%d/%m/%Y')}**. Date vicine con partite: **{suggerimenti}**.")
        else:
            # Calcoliamo il ritardo pre-match di ogni squadra fino al giorno prima di data_scelta
            df_pre = df_tutti[df_tutti["Data_dt"].dt.date < data_scelta]
            ritardi_pre = {}
            for sq_iter in set(partite_giorno["HomeTeam"]).union(set(partite_giorno["AwayTeam"])):
                p_sq = df_pre[(df_pre["HomeTeam"] == sq_iter) | (df_pre["AwayTeam"] == sq_iter)]
                rit_c = 0
                for _, r_p in p_sq.iterrows():
                    hg_p, ag_p = int(r_p["FTHG"]), int(r_p["FTAG"])
                    in_c = r_p["HomeTeam"] == sq_iter
                    if (in_c and hg_p == 2 and ag_p == 1) or (not in_c and ag_p == 2 and hg_p == 1):
                        rit_c = 0
                    else:
                        rit_c += 1
                ritardi_pre[sq_iter] = rit_c

            candidati = []
            for idx_m, row_m in partite_giorno.iterrows():
                for lato, sq_nome, in_c in [
                    ("Casa", row_m["HomeTeam"], True),
                    ("Trasferta", row_m["AwayTeam"], False),
                ]:
                    q_est = stima_quota_2_1(row_m, in_c, 8.75)
                    candidati.append({
                        "Campionato": row_m["Campionato"],
                        "Partita": f"{row_m['HomeTeam']} - {row_m['AwayTeam']}",
                        "Squadra Scelta": sq_nome,
                        "Lato": lato,
                        "Ritardo Pre-Match": ritardi_pre.get(sq_nome, 0),
                        "Quota 2-1": q_est,
                        "FTHG": int(row_m["FTHG"]),
                        "FTAG": int(row_m["FTAG"]),
                        "InCasa": in_c,
                    })

            df_cand = pd.DataFrame(candidati)
            # Evita di selezionare due squadre della stessa partita
            if criterio_selezione == "Top Ritardo Storico (1-2 per campionato)":
                df_cand = df_cand.sort_values(by="Ritardo Pre-Match", ascending=False)
                scelte = []
                partite_usate = set()
                count_per_camp = {}
                for _, c_row in df_cand.iterrows():
                    if c_row["Partita"] in partite_usate:
                        continue
                    camp_n = c_row["Campionato"]
                    if count_per_camp.get(camp_n, 0) >= 2 and len(scelte) < num_squadre_sim:
                        continue
                    scelte.append(c_row)
                    partite_usate.add(c_row["Partita"])
                    count_per_camp[camp_n] = count_per_camp.get(camp_n, 0) + 1
                    if len(scelte) >= num_squadre_sim:
                        break
                if len(scelte) < num_squadre_sim:
                    for _, c_row in df_cand.iterrows():
                        if c_row["Partita"] not in partite_usate:
                            scelte.append(c_row)
                            partite_usate.add(c_row["Partita"])
                            if len(scelte) >= num_squadre_sim:
                                break
                df_selezionate = pd.DataFrame(scelte)
            elif criterio_selezione == "Solo Squadre di Casa (più probabile 2-1)":
                df_casa = df_cand[df_cand["InCasa"]].sort_values(by="Ritardo Pre-Match", ascending=False)
                df_selezionate = df_casa.head(num_squadre_sim)
            else:
                seed_val = int(data_scelta.strftime("%Y%m%d"))
                df_shuf = df_cand.sample(frac=1, random_state=seed_val).drop_duplicates(subset=["Partita"])
                df_selezionate = df_shuf.head(num_squadre_sim)

            n_effettive = len(df_selezionate)
            puntata_singola = round(budget_totale / n_effettive, 2) if n_effettive > 0 else 0.0
            spesa_reale = round(puntata_singola * n_effettive, 2)

            righe_schedina = []
            incasso_totale = 0.0
            vinte_count = 0

            for _, s_row in df_selezionate.iterrows():
                hg, ag = s_row["FTHG"], s_row["FTAG"]
                preso = (s_row["InCasa"] and hg == 2 and ag == 1) or (not s_row["InCasa"] and ag == 2 and hg == 1)
                vincita = round(puntata_singola * s_row["Quota 2-1"], 2) if preso else 0.0
                if preso:
                    incasso_totale += vincita
                    vinte_count += 1
                righe_schedina.append({
                    "Campionato": s_row["Campionato"],
                    "Partita": s_row["Partita"],
                    "Giocata 2-1": f"{s_row['Squadra Scelta']} ({s_row['Lato']})",
                    "Ritardo Pre": s_row["Ritardo Pre-Match"],
                    "Puntata (€)": puntata_singola,
                    "Quota 2-1": s_row["Quota 2-1"],
                    "Risultato Reale": f"{hg}-{ag}",
                    "Esito": "✅ VINTA" if preso else "❌ Persa",
                    "Incasso (€)": vincita,
                })

            netto_giornata = round(incasso_totale - spesa_reale, 2)
            roi_giornata = round((netto_giornata / spesa_reale) * 100, 1) if spesa_reale > 0 else 0.0

            ks1, ks2, ks3, ks4 = st.columns(4)
            ks1.metric("Partite Giocate il " + data_scelta.strftime("%d/%m/%Y"), f"{len(partite_giorno)} match")
            ks2.metric("2-1 Indovinati", f"{vinte_count} / {n_effettive}", f"Puntata: €{puntata_singola:.2f}/cad")
            ks3.metric("Incasso Lordo", f"€{incasso_totale:,.2f}", f"Spesa: €{spesa_reale:,.2f}")
            ks4.metric("Bilancio Netto Giorno", f"€{netto_giornata:+,.2f}", f"{roi_giornata:+.1f}% ROI")

            st.dataframe(pd.DataFrame(righe_schedina), use_container_width=True, hide_index=True)

        st.markdown("---")
        # ==============================================================================
        # SEZIONE 2: ANALISI STORICA PER SINGOLO CAMPIONATO E PROGRESSIONE FIBONACCI
        # ==============================================================================
        st.markdown("### 📊 Analisi Dettagliata per Singolo Campionato & Progressione Fibonacci")
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            camp_scelto = st.selectbox("Campionato", list(campionati.keys()), index=0)
        with col_f2:
            tipo_risultato = st.selectbox(
                "Risultato Esatto Cercato",
                ["2-1 (Vittoria squadra 2-1)", "2-1 o 1-2 (Qualsiasi 2-1 nella partita)"],
                index=0,
            )

        df_calcio = df_tutti[df_tutti["Campionato"] == camp_scelto].copy().reset_index(drop=True)

        squadre_attuali = sorted(df_calcio[df_calcio["Stagione"] == "2026/27"]["HomeTeam"].unique().tolist())
        if not squadre_attuali:
            squadre_attuali = sorted(df_calcio["HomeTeam"].unique().tolist())

        riepilogo_completo = []
        dettagli_squadre = {}

        for sq in squadre_attuali:
            partite_sq = df_calcio[
                (df_calcio["HomeTeam"] == sq) | (df_calcio["AwayTeam"] == sq)
            ].copy().reset_index(drop=True)

            uscite = []
            ritardo = 0
            ritardi_storici = []

            for idx, r in partite_sq.iterrows():
                hg, ag = int(r["FTHG"]), int(r["FTAG"])
                in_casa = r["HomeTeam"] == sq
                vince_2_1 = (in_casa and hg == 2 and ag == 1) or (not in_casa and ag == 2 and hg == 1)
                qualsiasi_2_1 = (hg == 2 and ag == 1) or (hg == 1 and ag == 2)
                trovato = vince_2_1 if tipo_risultato.startswith("2-1 (Vittoria") else qualsiasi_2_1

                if trovato:
                    ritardi_storici.append(ritardo)
                    uscite.append({
                        "Data": r["Data_dt"].strftime("%d/%m/%Y"),
                        "Stagione": r["Stagione"],
                        "Partita": f"{r['HomeTeam']} - {r['AwayTeam']}",
                        "Risultato": f"{hg}-{ag}",
                        "Partite attese prima": ritardo,
                    })
                    ritardo = 0
                else:
                    ritardo += 1

            tot_partite = len(partite_sq)
            num_uscite = len(uscite)
            freq_pct = (num_uscite / tot_partite * 100) if tot_partite > 0 else 0
            rit_medio = np.mean(ritardi_storici) if ritardi_storici else tot_partite
            rit_max = max(ritardi_storici + [ritardo])
            indice_opp = round(ritardo / rit_medio, 2) if rit_medio > 0 else 0

            riepilogo_completo.append({
                "Squadra": sq,
                "Partite": tot_partite,
                "Uscite 2-1": num_uscite,
                "Frequenza %": round(freq_pct, 1),
                "Ritardo Attuale": ritardo,
                "Ritardo Medio": round(rit_medio, 1),
                "Ritardo Max": rit_max,
                "Indice Ritardo (Att/Med)": indice_opp,
            })
            dettagli_squadre[sq] = (partite_sq, uscite, rit_max)

        df_all = pd.DataFrame(riepilogo_completo)
        df_affidabili = df_all[df_all["Partite"] >= 30].sort_values(
            by=["Indice Ritardo (Att/Med)", "Frequenza %"], ascending=[False, False]
        )
        squadra_esatta = df_affidabili.iloc[0]["Squadra"] if not df_affidabili.empty else df_all.iloc[0]["Squadra"]
        row_top = df_affidabili.iloc[0] if not df_affidabili.empty else df_all.iloc[0]

        st.success(
            f"🎯 **Squadra Esatta Individuata ({camp_scelto}): {squadra_esatta}** — "
            f"Ritardo attuale: **{row_top['Ritardo Attuale']} partite** (Media storica: {row_top['Ritardo Medio']}, "
            f"Indice pressione: **{row_top['Indice Ritardo (Att/Med)']}x**, Frequenza: {row_top['Frequenza %']}%)"
        )

        st.dataframe(df_all.sort_values(by="Indice Ritardo (Att/Med)", ascending=False), use_container_width=True, hide_index=True)

        idx_default = squadre_attuali.index(squadra_esatta) if squadra_esatta in squadre_attuali else 0
        sq_focus = st.selectbox("🔍 Approfondisci storicamente e simula Fibonacci su:", squadre_attuali, index=idx_default)
        partite_sq, uscite_sq, rit_max_sq = dettagli_squadre[sq_focus]

        with st.expander("🧮 Simulatore Matematico Fibonacci su Dati Reali (2021–2026/27)", expanded=True):
            cf1, cf2, cf3 = st.columns(3)
            with cf1:
                puntata_base = st.number_input("Unità Base Fibonacci (€)", 1.0, 50.0, 2.0, 1.0)
            with cf2:
                quota_media = st.number_input("Quota Media Fallback 2-1", 5.0, 15.0, 8.5, 0.5)
            with cf3:
                usa_quote_reali = st.checkbox("Calibra con Quote Reali Storiche", value=True)

            fib = [1, 1]
            for _ in range(45):
                fib.append(fib[-1] + fib[-2])

            passo = 0
            esposizione_max = 0.0
            esposizione_corrente = 0.0
            passo_max = 0
            saldo_sim = 0.0

            for _, r in partite_sq.iterrows():
                hg, ag = int(r["FTHG"]), int(r["FTAG"])
                in_casa = r["HomeTeam"] == sq_focus
                vince_2_1 = (in_casa and hg == 2 and ag == 1) or (not in_casa and ag == 2 and hg == 1)
                qualsiasi_2_1 = (hg == 2 and ag == 1) or (hg == 1 and ag == 2)
                trovato = vince_2_1 if tipo_risultato.startswith("2-1 (Vittoria") else qualsiasi_2_1

                quota_match = stima_quota_2_1(r, in_casa, quota_media) if usa_quote_reali else quota_media
                puntata = fib[min(passo, len(fib) - 1)] * puntata_base
                esposizione_corrente += puntata
                if esposizione_corrente > esposizione_max:
                    esposizione_max = esposizione_corrente
                if passo + 1 > passo_max:
                    passo_max = passo + 1

                if trovato:
                    vincita_netta = (puntata * quota_match) - esposizione_corrente
                    saldo_sim += vincita_netta
                    esposizione_corrente = 0.0
                    passo = max(0, passo - 2)
                else:
                    passo += 1

            m_f1, m_f2, m_f3 = st.columns(3)
            m_f1.metric("Passo Max Raggiunto", f"Livello {passo_max}")
            m_f2.metric("Capitale Max Richiesto", f"€{esposizione_max:,.2f}")
            m_f3.metric("Saldo Storico 2021–2026/27", f"€{saldo_sim:+,.2f}")

        st.subheader(f"📅 Storico Date in cui è uscito il 2-1 per {sq_focus}")
        if uscite_sq:
            st.dataframe(pd.DataFrame(uscite_sq).iloc[::-1], use_container_width=True, hide_index=True)
        else:
            st.write("Nessuna uscita registrata nel periodo.")
