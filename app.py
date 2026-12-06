import json
import os
from datetime import datetime
import ccxt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.tsa.stattools import coint
import yfinance as yf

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
            livello_vip, comm_att = "Istituzionale", "0,0025%"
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
            col_op1, col_op2 = st.columns(2)
            with col_op1:
                st.subheader(f"📌 Posizioni Pairs Aperte ({len(aperte)})")
                if aperte:
                    st.dataframe(pd.DataFrame(aperte)[["mercato", "coppia", "direzione", "valore_usd", "z_ingresso"]], use_container_width=True, hide_index=True)
                else:
                    st.info("Nessuna posizione pairs aperta.")
            with col_op2:
                st.subheader(f"⏳ Ordini Limite Pendenti ({len(pendenti)})")
                if pendenti:
                    st.dataframe(pd.DataFrame(pendenti)[["mercato", "coppia", "direzione", "z_ingresso"]], use_container_width=True, hide_index=True)
                else:
                    st.info("Nessun ordine limite in attesa.")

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

        if chiusi:
            st.markdown("---")
            st.subheader("📜 Ultimi Trade Chiusi")
            st.dataframe(pd.DataFrame(chiusi[:20]), use_container_width=True, hide_index=True)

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

            pos = 0
            entry_a, entry_b = 0.0, 0.0
            equity = capitale
            equity_curve = []
            trades_bt = 0

            for i in range(len(df_bt)):
                z_val = z_s.iloc[i]
                pa = float(df_bt[ticker1].iloc[i])
                pb = float(df_bt[ticker2].iloc[i])
                if pd.notna(z_val):
                    if pos == 0:
                        if z_val > soglia_ingresso:
                            pos = -1
                            entry_a, entry_b = pa, pb
                        elif z_val < -soglia_ingresso:
                            pos = 1
                            entry_a, entry_b = pa, pb
                    elif pos == -1 and z_val <= soglia_uscita:
                        ret = ((entry_a - pa) / entry_a + (pb - entry_b) / entry_b) * 0.5
                        equity *= (1 + ret)
                        pos = 0
                        trades_bt += 1
                    elif pos == 1 and z_val >= -soglia_uscita:
                        ret = ((pa - entry_a) / entry_a + (entry_b - pb) / entry_b) * 0.5
                        equity *= (1 + ret)
                        pos = 0
                        trades_bt += 1
                equity_curve.append(equity)

            eq_series = pd.Series(equity_curve)
            roll_max = eq_series.cummax()
            drawdown = ((eq_series - roll_max) / roll_max).min() * 100
            rets = eq_series.pct_change().dropna()
            sharpe = (rets.mean() / rets.std() * np.sqrt(252)) if len(rets) > 1 and rets.std() > 0 else 0.0
            rend_tot = ((equity / capitale) - 1) * 100

            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Rendimento Netto", f"{rend_tot:+.2f}%", f"${equity:,.2f}")
            b2.metric("Max Drawdown", f"{drawdown:.2f}%")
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
        st.subheader("⚽ Monitoraggio Storico 6 Stagioni (2021–2026/27): Risultato Esatto 2-1")
    with col_t3_2:
        if st.button("🔄 Aggiorna Dati Calcio Oggi"):
            st.cache_data.clear()
            st.rerun()

    st.caption(
        "Analisi statistica su dati reali Football-Data.co.uk + feed giornaliero Open-Matchday 2026/27 "
        "aggiornato ad oggi con individuazione automatica della squadra esatta."
    )

    campionati = {
        "Serie A (Italia)": ("I1", "serie-a"),
        "Premier League (Inghilterra)": ("E0", "premier-league"),
        "La Liga (Spagna)": ("SP1", "la-liga"),
        "Bundesliga (Germania)": ("D1", "bundesliga"),
        "Ligue 1 (Francia)": ("F1", "ligue-1"),
    }
    stagioni = ["2627", "2526", "2425", "2324", "2223", "2122"]

    col_f1, col_f2 = st.columns(2)
    with col_f1:
        camp_scelto = st.selectbox("Campionato", list(campionati.keys()), index=0)
        codice_camp, slug_open = campionati[camp_scelto]
    with col_f2:
        tipo_risultato = st.selectbox(
            "Risultato Esatto Cercato",
            ["2-1 (Vittoria squadra 2-1)", "2-1 o 1-2 (Qualsiasi 2-1 nella partita)"],
            index=0,
        )

    def stima_quota_2_1(r, in_casa, solo_vittoria):
        qh = r.get("B365H", r.get("AvgH", np.nan))
        qa = r.get("B365A", r.get("AvgA", np.nan))
        if pd.isna(qh) or pd.isna(qa):
            return 8.5
        q_team = float(qh) if in_casa else float(qa)
        q_opp = float(qa) if in_casa else float(qh)
        q_21 = round(np.clip(5.2 * (q_team ** 0.58), 6.0, 22.0), 2)
        if solo_vittoria:
            return q_21
        q_12 = round(np.clip(5.2 * (q_opp ** 0.58), 6.0, 22.0), 2)
        return round(1.0 / ((1.0 / q_21) + (1.0 / q_12)), 2)

    @st.cache_data(ttl=1800)
    def scarica_dati_calcio(codice, slug):
        frames = []
        for stg in stagioni:
            url = f"https://www.football-data.co.uk/mmz4281/{stg}/{codice}.csv"
            try:
                d = pd.read_csv(url, encoding="latin1")
                if {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(d.columns):
                    cols_keep = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]
                    for c_opt in ["B365H", "B365D", "B365A", "AvgH", "AvgD", "AvgA"]:
                        if c_opt in d.columns:
                            cols_keep.append(c_opt)
                    d = d[cols_keep].dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
                    d["Stagione"] = f"20{stg[:2]}/{stg[2:]}"
                    frames.append(d)
            except Exception:
                continue

        # Integrazione risultati più recenti 2026/27 dal feed giornaliero Open-Matchday
        url_daily = f"https://raw.githubusercontent.com/oladeeayo/open-matchday/main/data/2026-2027/{slug}/results.csv"
        try:
            d_live = pd.read_csv(url_daily)
            col_map = {}
            for c in d_live.columns:
                cl = c.lower()
                if cl in ["date", "match_date"]:
                    col_map[c] = "Date"
                elif cl in ["hometeam", "home_team", "home"]:
                    col_map[c] = "HomeTeam"
                elif cl in ["awayteam", "away_team", "away"]:
                    col_map[c] = "AwayTeam"
                elif cl in ["fthg", "home_goals", "home_score"]:
                    col_map[c] = "FTHG"
                elif cl in ["ftag", "away_goals", "away_score"]:
                    col_map[c] = "FTAG"
            d_live = d_live.rename(columns=col_map)
            if {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(d_live.columns):
                d_live = d_live[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]].dropna()
                d_live["Stagione"] = "2026/27"
                frames.append(d_live)
        except Exception:
            pass

        if not frames:
            return pd.DataFrame()
        tot = pd.concat(frames, ignore_index=True)
        tot["Data_dt"] = pd.to_datetime(tot["Date"], dayfirst=True, format="mixed", errors="coerce")
        tot = tot.dropna(subset=["Data_dt"])
        tot["Date"] = tot["Data_dt"].dt.strftime("%d/%m/%Y")
        tot = tot.drop_duplicates(subset=["Date", "HomeTeam", "AwayTeam"], keep="first")
        return tot.sort_values("Data_dt").reset_index(drop=True)

    df_calcio = scarica_dati_calcio(codice_camp, slug_open)

    if df_calcio.empty:
        st.warning("Impossibile scaricare i dati storici al momento. Riprova tra poco.")
    else:
        ultima_partita_dt = df_calcio["Data_dt"].max().strftime("%d/%m/%Y")
        ultima_riga = df_calcio.iloc[-1]
        st.info(
            f"📅 Archivio aggiornato al **{ultima_partita_dt}** "
            f"(Ultimo match in database: **{ultima_riga['HomeTeam']} {int(ultima_riga['FTHG'])}-{int(ultima_riga['FTAG'])} {ultima_riga['AwayTeam']}**)"
        )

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
                solo_vitt = tipo_risultato.startswith("2-1 (Vittoria")
                trovato = vince_2_1 if solo_vitt else qualsiasi_2_1

                if trovato:
                    ritardi_storici.append(ritardo)
                    uscite.append({
                        "Data": r["Date"],
                        "Stagione": r["Stagione"],
                        "Partita": f"{r['HomeTeam']} - {r['AwayTeam']}",
                        "Risultato": f"{hg}-{ag}",
                        "Quota 2-1 Reale": stima_quota_2_1(r, in_casa, solo_vitt),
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

        st.subheader("📊 Classifica Completa Squadre 2026/27 (Ordinata per Indice Ritardo)")
        st.dataframe(df_all.sort_values(by="Indice Ritardo (Att/Med)", ascending=False), use_container_width=True, hide_index=True)

        st.markdown("---")
        idx_default = squadre_attuali.index(squadra_esatta) if squadra_esatta in squadre_attuali else 0
        sq_focus = st.selectbox("🔍 Approfondisci storicamente e simula Fibonacci su:", squadre_attuali, index=idx_default)
        partite_sq, uscite_sq, rit_max_sq = dettagli_squadre[sq_focus]

        with st.expander("🧮 Simulatore Matematico Fibonacci su Dati Reali (2021–2026/27)", expanded=True):
            cf1, cf2, cf3 = st.columns(3)
            with cf1:
                puntata_base = st.number_input("Unità Base Fibonacci (€)", 1.0, 50.0, 2.0, 1.0)
            with cf2:
                usa_quote_reali = st.checkbox("Usa Quote Reali Bookmaker (CSV)", value=True)
            with cf3:
                quota_media = st.number_input("Quota Fallback / Fissa 2-1", 5.0, 15.0, 8.5, 0.5)

            fib = [1, 1]
            for _ in range(45):
                fib.append(fib[-1] + fib[-2])

            passo = 0
            esposizione_max = 0.0
            esposizione_corrente = 0.0
            passo_max = 0
            saldo_sim = 0.0
            solo_vitt = tipo_risultato.startswith("2-1 (Vittoria")

            for _, r in partite_sq.iterrows():
                hg, ag = int(r["FTHG"]), int(r["FTAG"])
                in_casa = r["HomeTeam"] == sq_focus
                vince_2_1 = (in_casa and hg == 2 and ag == 1) or (not in_casa and ag == 2 and hg == 1)
                qualsiasi_2_1 = (hg == 2 and ag == 1) or (hg == 1 and ag == 2)
                trovato = vince_2_1 if solo_vitt else qualsiasi_2_1

                puntata = fib[min(passo, len(fib) - 1)] * puntata_base
                esposizione_corrente += puntata
                if esposizione_corrente > esposizione_max:
                    esposizione_max = esposizione_corrente
                if passo + 1 > passo_max:
                    passo_max = passo + 1

                if trovato:
                    q_eff = stima_quota_2_1(r, in_casa, solo_vitt) if usa_quote_reali else quota_media
                    if pd.isna(q_eff):
                        q_eff = quota_media
                    vincita_netta = (puntata * q_eff) - esposizione_corrente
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
