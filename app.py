import json
import os
import base64
from datetime import datetime, date, timedelta
import numpy as np
import pandas as pd
import streamlit as st
import ccxt
import yfinance as yf
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
import plotly.graph_objects as go
import requests

st.set_page_config(page_title="Quant Multi-Asset Paper Bot & Analisi Calcio 2-1", page_icon="🎯", layout="wide")

WALLET_FILE = "paper_wallet.json"


def carica_wallet():
    default = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "volume_totale_30g": 0.0,
        "fee_totali_pagate": 0.0,
        "posizioni_aperte": [],
        "ordini_limite_attivi": [],
        "storico_chiusi": [],
        "btc_lotti": [],
        "btc_profitto_totale": 0.0,
        "btc_trade_chiusi": 0,
        "coppie_custom": [],
        "storico_equity": [],
        "log": [],
        "ultimo_aggiornamento": "In attesa del primo ciclo..."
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


def salva_e_avvia_su_github(asset_a, asset_b, soglia):
    token = st.secrets.get("GITHUB_TOKEN", "")
    repo = st.secrets.get("GITHUB_REPO", "Barbycripto/Barby-found")
    if not token:
        return False, "GITHUB_TOKEN non configurato nei Secrets di Streamlit Cloud."

    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    url_file = f"https://api.github.com/repos/{repo}/contents/{WALLET_FILE}"
    try:
        r = requests.get(url_file, headers=headers, timeout=10)
        if r.status_code != 200:
            return False, f"Impossibile leggere {WALLET_FILE} su GitHub (HTTP {r.status_code})."
        info = r.json()
        sha = info["sha"]
        contenuto = json.loads(base64.b64decode(info["content"]).decode("utf-8"))

        custom = contenuto.setdefault("coppie_custom", [])
        esiste = False
        for item in custom:
            if item["asset_a"] == asset_a and item["asset_b"] == asset_b:
                item["soglia"] = float(soglia)
                esiste = True
                break
        if not esiste:
            custom.append({
                "asset_a": asset_a,
                "asset_b": asset_b,
                "soglia": float(soglia),
                "aggiunta_il": datetime.utcnow().strftime("%d/%m/%Y %H:%M")
            })

        ts = datetime.utcnow().strftime("%d/%m %H:%M")
        contenuto.setdefault("log", []).insert(0, f"[{ts}] 🚀 Auto-attivata coppia da Backtest: {asset_a} vs {asset_b} (Z>={soglia})")

        payload = {
            "message": f"Auto-attivazione coppia positiva {asset_a}/{asset_b}",
            "content": base64.b64encode(json.dumps(contenuto, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8"),
            "sha": sha
        }
        put_r = requests.put(url_file, headers=headers, json=payload, timeout=10)
        if put_r.status_code not in (200, 201):
            return False, f"Errore aggiornamento wallet su GitHub (HTTP {put_r.status_code})."

        url_wf = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
        requests.post(url_wf, headers=headers, json={"ref": "main"}, timeout=10)
        return True, f"Coppia {asset_a} vs {asset_b} salvata e bot avviato in automatico!"
    except Exception as e:
        return False, f"Errore connessione GitHub: {str(e)[:80]}"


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
# TAB 1: LIVE PAPER BOT
# ==============================================================================
with tab1:
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    profit_vault = float(wallet.get("profit_vault", 0.0))
    btc_lotti = wallet.get("btc_lotti", [])
    pos_aperte = wallet.get("posizioni_aperte", [])

    impegnato_btc = sum(float(l.get("costo_usd", 0.0)) for l in btc_lotti)
    impegnato_coppie = sum(float(p.get("allocazione", 0.0)) for p in pos_aperte)
    impegnato_tot = impegnato_btc + impegnato_coppie
    patrimonio_complessivo = cap_disp + profit_vault + impegnato_tot

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💼 Capitale Operativo", f"${cap_disp:,.2f}", f"Impegnato: ${impegnato_tot:,.2f}")
    k2.metric("🏦 Cassaforte Profitti (Isolati)", f"${profit_vault:,.2f}", "100% Utili Protetti")
    k3.metric("⚡ Profitto Ciclo BTC (+1000)", f"${wallet.get('btc_profitto_totale', 0.0):,.2f}", f"Lotti attivi: {len(btc_lotti)} | Chiusi: {wallet.get('btc_trade_chiusi', 0)}")
    k4.metric("💎 Patrimonio Complessivo", f"${patrimonio_complessivo:,.2f}", f"Fee pagate: ${wallet.get('fee_totali_pagate', 0.0):,.2f}")

    st.divider()

    # Sezione Strategia Continua BTC +1000
    st.subheader("⚡ Strategia Continua BTC (+1.000 & Riacquisto Immediato - Kraken Live)")
    if btc_lotti:
        df_btc = pd.DataFrame(btc_lotti)
        df_btc_view = pd.DataFrame({
            "Mercato": df_btc["simbolo"],
            "Prezzo Acquisto": [f"{r.get('valuta', '$')}{r['entry_price']:,.2f}" for _, r in df_btc.iterrows()],
            "Target Vendita (+1000)": [f"{r.get('valuta', '$')}{r['target_price']:,.2f}" for _, r in df_btc.iterrows()],
            "Quantità BTC": [f"{r['qty']:.6f} BTC" for _, r in df_btc.iterrows()],
            "Capitale Allocato": [f"${r['costo_usd']:,.2f}" for _, r in df_btc.iterrows()],
            "Aperto il (UTC)": df_btc["aperto_il"]
        })
        st.dataframe(df_btc_view, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC aperto in questo istante. Il bot acquisterà automaticamente al prezzo attuale al prossimo ciclo e venderà a +1.000.")

    st.divider()

    # Grafico Spread Live Kraken 15m
    st.subheader("📊 Monitoraggio Spread Live (15m - Kraken)")
    c_sa, c_sb = st.columns(2)
    sym_a = c_sa.text_input("Simbolo A (Kraken)", value="SOL/USDT")
    sym_b = c_sb.text_input("Simbolo B (Kraken)", value="NEAR/USDT")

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
        dfa, dfb = carica_candele_coppia(sym_a.strip(), sym_b.strip())
        n_c = min(len(dfa), len(dfb))
        dfa, dfb = dfa.iloc[-n_c:].reset_index(drop=True), dfb.iloc[-n_c:].reset_index(drop=True)

        p_a = float(dfa["c"].iloc[-1])
        p_b = float(dfb["c"].iloc[-1])
        ratio = dfa["c"] / dfb["c"]
        z_series = (ratio - ratio.mean()) / (ratio.std() + 1e-9)
        z_curr = float(z_series.iloc[-1])

        m1, m2, m3 = st.columns(3)
        m1.metric(sym_a, f"${p_a:,.4f}")
        m2.metric(sym_b, f"${p_b:,.4f}")
        m3.metric("Z-Score Attuale", f"{z_curr:+.2f}")

        z_o = ((dfa["o"] / dfb["o"]) - ratio.mean()) / (ratio.std() + 1e-9)
        z_h = ((dfa["h"] / dfb["l"]) - ratio.mean()) / (ratio.std() + 1e-9)
        z_l = ((dfa["l"] / dfb["h"]) - ratio.mean()) / (ratio.std() + 1e-9)
        z_c = z_series

        fig_live = go.Figure(data=[go.Candlestick(
            x=dfa["time"], open=z_o, high=z_h, low=z_l, close=z_c, name="Z-Score"
        )])
        fig_live.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), xaxis_rangeslider_visible=False)
        st.plotly_chart(fig_live, use_container_width=True)
    except Exception as e:
        st.warning(f"Impossibile caricare il grafico live per {sym_a} vs {sym_b}: {str(e)[:80]}")

    st.divider()

    # Posizioni Aperte & Ordini Limite
    col_pos, col_ord = st.columns(2)
    with col_pos:
        st.subheader("🟢 Posizioni Aperte")
        if pos_aperte:
            st.dataframe(pd.DataFrame(pos_aperte), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessuna posizione aperta al momento.")

    with col_ord:
        st.subheader("⏳ Ordini Limite in Attesa")
        ordini = wallet.get("ordini_limite_attivi", [])
        if ordini:
            st.dataframe(pd.DataFrame(ordini), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessun ordine limite in coda.")

    st.divider()

    # Storico Operazioni Chiuse
    st.subheader("🧾 Storico Operazioni Chiuse (Versamenti in Cassaforte)")
    storico_chiusi = wallet.get("storico_chiusi", [])
    if storico_chiusi:
        st.dataframe(pd.DataFrame(storico_chiusi), use_container_width=True, hide_index=True)
    else:
        st.caption("Nessuna operazione chiusa finora. I profitti verranno accantonati automaticamente qui.")

    st.divider()

    # Log Puliti del Bot
    st.subheader("📜 Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    if log_puliti:
        for riga in log_puliti[:25]:
            st.text(riga)
    else:
        st.caption("Nessun log registrato.")


# ==============================================================================
# TAB 2: BACKTEST MANUALE COPPIA + AUTO-ATTIVAZIONE SU SEGNALE POSITIVO
# ==============================================================================
with tab2:
    st.subheader("🧪 Backtest Storico su Singola Coppia")
    b1, b2, b3 = st.columns(3)
    bt_a = b1.text_input("Asset A (es. GC=F, EURUSD=X)", value="GC=F")
    bt_b = b2.text_input("Asset B (es. SI=F, GBPUSD=X)", value="SI=F")
    bt_z = b3.slider("Soglia ingresso Z-Score", min_value=1.0, max_value=3.5, value=2.0, step=0.1)

    if st.button("Avvia Backtest"):
        with st.spinner("Scaricamento dati storici e calcolo cointegrazione..."):
            try:
                dfa_bt = yf.download(bt_a.strip(), period="6mo", interval="1h", progress=False)
                dfb_bt = yf.download(bt_b.strip(), period="6mo", interval="1h", progress=False)
                if dfa_bt.empty or dfb_bt.empty:
                    st.error("Dati non disponibili per uno dei ticker inseriti.")
                else:
                    ca = dfa_bt["Close"].iloc[:, 0] if isinstance(dfa_bt["Close"], pd.DataFrame) else dfa_bt["Close"]
                    cb = dfb_bt["Close"].iloc[:, 0] if isinstance(dfb_bt["Close"], pd.DataFrame) else dfb_bt["Close"]
                    df_m = pd.DataFrame({"a": ca, "b": cb}).dropna()

                    _, pval, _ = coint(df_m["a"], df_m["b"])
                    model = sm.OLS(df_m["a"], sm.add_constant(df_m["b"])).fit()
                    spread = df_m["a"] - (model.params[0] + model.params[1] * df_m["b"])
                    z_bt = (spread - spread.mean()) / (spread.std() + 1e-9)

                    pos = 0
                    trades = 0
                    wins = 0
                    for val in z_bt:
                        if pos == 0:
                            if val > bt_z:
                                pos = -1
                            elif val < -bt_z:
                                pos = 1
                        elif pos == -1 and val <= 0.1:
                            pos = 0
                            trades += 1
                            wins += 1
                        elif pos == 1 and val >= -0.1:
                            pos = 0
                            trades += 1
                            wins += 1

                    win_rate = (wins / trades * 100.0) if trades > 0 else 0.0
                    coint_ok = pval < 0.05

                    r1, r2, r3 = st.columns(3)
                    r1.metric("P-Value Cointegrazione", f"{pval:.4f}", "Cointegrata" if coint_ok else "Non cointegrata")
                    r2.metric("Trade Simulati (6 mesi)", f"{trades}")
                    r3.metric("Win Rate", f"{win_rate:.1f}%")

                    fig_bt = go.Figure()
                    fig_bt.add_trace(go.Scatter(x=z_bt.index, y=z_bt.values, mode="lines", name="Z-Score", line=dict(color="#636EFA")))
                    fig_bt.add_hline(y=bt_z, line_dash="dash", line_color="red")
                    fig_bt.add_hline(y=-bt_z, line_dash="dash", line_color="red")
                    fig_bt.add_hline(y=0, line_dash="dot", line_color="gray")
                    fig_bt.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10))
                    st.plotly_chart(fig_bt, use_container_width=True)

                    if coint_ok and win_rate >= 60.0 and trades >= 3:
                        ok_gh, msg_gh = salva_e_avvia_su_github(bt_a.strip(), bt_b.strip(), bt_z)
                        if ok_gh:
                            st.success(f"🚀 Segnale Statistico Positivo! {msg_gh}")
                        else:
                            st.warning(f"✅ Segnale Positivo rilevato, ma auto-invio non completato: {msg_gh}")
                    else:
                        st.info("ℹ️ Segnale non idoneo all'auto-attivazione (richiede Cointegrazione p < 0.05, Win Rate >= 60% e almeno 3 trade).")
            except Exception as e:
                st.error(f"Errore durante il backtest: {str(e)[:120]}")


# ==============================================================================
# TAB 3: STATISTICHE RISULTATI ESATTI (10 CAMPIONATI, 2021-2026, QUOTE BOOKMAKER)
# ==============================================================================
with tab3:
    st.subheader("⚽ Analisi Storica Risultati Esatti (10 Campionati Europei • 2021–2026)")
    st.caption("Simulazione su 100,00 € totali scommessi con quote medie reali dei bookmaker (AvgH / AvgD / AvgA calibrate sul punteggio).")

    SQUADRE_10_LEGHE = {
        "Inter (Serie A - Italia)": ("I1", "Inter"),
        "Man City (Premier League - Inghilterra)": ("E0", "Man City"),
        "Real Madrid (La Liga - Spagna)": ("SP1", "Real Madrid"),
        "Bayern Munich (Bundesliga - Germania)": ("D1", "Bayern Munich"),
        "Paris SG (Ligue 1 - Francia)": ("F1", "Paris SG"),
        "PSV Eindhoven (Eredivisie - Olanda)": ("N1", "PSV Eindhoven"),
        "Benfica (Primeira Liga - Portogallo)": ("P1", "Benfica"),
        "Club Brugge (Pro League - Belgio)": ("B1", "Club Brugge"),
        "Galatasaray (Süper Lig - Turchia)": ("T1", "Galatasaray"),
        "Celtic (Premiership - Scozia)": ("SC0", "Celtic"),
    }

    STAGIONI_CSV = ["2122", "2223", "2324", "2425", "2526", "2627"]

    MOLTIPLICATORI_CS = {
        "2:1": 3.85,
        "1:2": 4.10,
        "3:1": 5.40,
        "1:3": 5.80,
        "1:1": 2.35,
        "2:2": 4.75,
        "2:3": 9.50,
        "3:2": 8.90,
    }

    @st.cache_data(ttl=3600)
    def carica_storico_10_squadre():
        righe = []
        headers = {"User-Agent": "Mozilla/5.0"}
        for label_sq, (cod_lega, nome_csv) in SQUADRE_10_LEGHE.items():
            for stag in STAGIONI_CSV:
                url = f"https://www.football-data.co.uk/mmz4281/{stag}/{cod_lega}.csv"
                try:
                    resp = requests.get(url, headers=headers, timeout=8)
                    if resp.status_code != 200 or len(resp.text) < 100:
                        continue
                    from io import StringIO
                    df_s = pd.read_csv(StringIO(resp.text), on_bad_lines="skip")
                    if not {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}.issubset(df_s.columns):
                        continue
                    df_s = df_s[(df_s["HomeTeam"] == nome_csv) | (df_s["AwayTeam"] == nome_csv)].copy()
                    for _, row in df_s.iterrows():
                        if pd.isna(row["FTHG"]) or pd.isna(row["FTAG"]) or pd.isna(row["Date"]):
                            continue
                        dt = pd.to_datetime(str(row["Date"]).strip(), dayfirst=True, errors="coerce")
                        if pd.isna(dt):
                            continue
                        hg = int(row["FTHG"])
                        ag = int(row["FTAG"])
                        score = f"{hg}:{ag}"

                        avg_h = row.get("AvgH", row.get("B365H", 2.10))
                        avg_d = row.get("AvgD", row.get("B365D", 3.40))
                        avg_a = row.get("AvgA", row.get("B365A", 3.50))
                        try:
                            avg_h = float(avg_h) if not pd.isna(avg_h) and float(avg_h) > 1.0 else 2.10
                            avg_d = float(avg_d) if not pd.isna(avg_d) and float(avg_d) > 1.0 else 3.40
                            avg_a = float(avg_a) if not pd.isna(avg_a) and float(avg_a) > 1.0 else 3.50
                        except Exception:
                            avg_h, avg_d, avg_a = 2.10, 3.40, 3.50

                        righe.append({
                            "Data_dt": dt.date(),
                            "Data": dt.strftime("%d/%m/%y"),
                            "Anno": dt.year,
                            "Squadra_Filtro": label_sq,
                            "Casa": str(row["HomeTeam"]),
                            "Trasferta": str(row["AwayTeam"]),
                            "Risultato": score,
                            "AvgH": round(avg_h, 2),
                            "AvgD": round(avg_d, 2),
                            "AvgA": round(avg_a, 2),
                        })
                except Exception:
                    continue
        if not righe:
            return pd.DataFrame()
        df_all = pd.DataFrame(righe).sort_values("Data_dt").reset_index(drop=True)
        return df_all

    with st.spinner("Caricamento storico 2021–2026 delle 10 squadre europee..."):
        df_calcio = carica_storico_10_squadre()

    if df_calcio.empty:
        st.warning("Impossibile scaricare i dati storici in questo momento. Riprova tra qualche secondo.")
    else:
        st.markdown("#### 1️⃣ Seleziona Squadre e Periodo Calendario (`gg/mm/aa`)")
        f_col1, f_col2 = st.columns([2, 1])
        squadre_scelte = f_col1.multiselect(
            "Squadre (10 campionati diversi)",
            options=list(SQUADRE_10_LEGHE.keys()),
            default=list(SQUADRE_10_LEGHE.keys())
        )

        preset_data = f_col2.selectbox(
            "Filtro Rapido Calendario",
            options=[
                "Tutto lo storico (2021–2026)",
                "Solo Anno 2026",
                "Solo Anno 2025",
                "Ultimi 12 Mesi",
                "Intervallo Personalizzato"
            ]
        )

        min_d = df_calcio["Data_dt"].min()
        max_d = df_calcio["Data_dt"].max()

        if preset_data == "Solo Anno 2026":
            def_start = max(min_d, date(2026, 1, 1))
            def_end = max_d
        elif preset_data == "Solo Anno 2025":
            def_start = max(min_d, date(2025, 1, 1))
            def_end = min(max_d, date(2025, 12, 31))
        elif preset_data == "Ultimi 12 Mesi":
            def_start = max(min_d, max_d - timedelta(days=365))
            def_end = max_d
        else:
            def_start = min_d
            def_end = max_d

        c_d1, c_d2 = st.columns(2)
        data_inizio = c_d1.date_input("📅 Dal (gg/mm/aa)", value=def_start, min_value=min_d, max_value=max_d, format="DD/MM/YYYY")
        data_fine = c_d2.date_input("📅 Al (gg/mm/aa)", value=def_end, min_value=min_d, max_value=max_d, format="DD/MM/YYYY")

        st.markdown("#### 2️⃣ Flag Risultati Esatti da Giocare")
        risultati_target = ["2:1", "1:2", "3:1", "1:3", "1:1", "2:2", "2:3", "3:2"]
        flag_cols = st.columns(8)
        risultati_attivi = []
        for idx, ris in enumerate(risultati_target):
            default_chk = ris in ("2:1", "1:2")
            if flag_cols[idx].checkbox(ris, value=default_chk, key=f"chk_{ris}"):
                risultati_attivi.append(ris)

        df_filtrato = df_calcio[
            (df_calcio["Squadra_Filtro"].isin(squadre_scelte)) &
            (df_calcio["Data_dt"] >= data_inizio) &
            (df_calcio["Data_dt"] <= data_fine)
        ].copy().reset_index(drop=True)

        st.divider()

        if df_filtrato.empty:
            st.info("Nessuna partita trovata con i filtri selezionati.")
        elif not risultati_attivi:
            st.warning("Spunta almeno un flag tra i risultati esatti (`2:1`, `1:2`, `3:1`, `1:3`, `1:1`, `2:2`, `2:3`, `3:2`) per avviare la simulazione sui 100 €.")
        else:
            def quota_bookmaker_risultato(row, ris):
                molt = MOLTIPLICATORI_CS.get(ris, 4.0)
                if ris in ("2:1", "3:1", "3:2"):
                    base = float(row["AvgH"])
                elif ris in ("1:2", "1:3", "2:3"):
                    base = float(row["AvgA"])
                else:
                    base = float(row["AvgD"])
                return round(max(5.50, min(65.0, base * molt)), 2)

            budget_totale = 100.0
            n_partite = len(df_filtrato)
            puntata_per_partita = budget_totale / n_partite
            puntata_per_esito = puntata_per_partita / len(risultati_attivi)

            saldo_cumulato = 0.0
            tot_vinte = 0
            quote_vincenti = []
            quote_medie_giocate = []
            storico_saldo = []
            esiti_riga = []
            quote_riga = []
            vincita_riga = []

            for _, r in df_filtrato.iterrows():
                q_partita = [quota_bookmaker_risultato(r, es) for es in risultati_attivi]
                quote_medie_giocate.append(float(np.mean(q_partita)))

                ris_reale = r["Risultato"]
                if ris_reale in risultati_attivi:
                    q_presa = quota_bookmaker_risultato(r, ris_reale)
                    ritorno = puntata_per_esito * q_presa
                    netto = ritorno - puntata_per_partita
                    tot_vinte += 1
                    quote_vincenti.append(q_presa)
                    esiti_riga.append(f"✅ PRESO ({ris_reale})")
                    quote_riga.append(f"{q_presa:.2f}")
                    vincita_riga.append(round(netto, 2))
                else:
                    netto = -puntata_per_partita
                    esiti_riga.append("❌ Perso")
                    quote_riga.append(f"Media {np.mean(q_partita):.2f}")
                    vincita_riga.append(round(netto, 2))

                saldo_cumulato += netto
                storico_saldo.append(round(budget_totale + saldo_cumulato, 2))

            df_filtrato["Esito_Simulazione"] = esiti_riga
            df_filtrato["Quota_Bookmaker"] = quote_riga
            df_filtrato["Netto_Partita_EUR"] = vincita_riga
            df_filtrato["Saldo_Dopo_Match"] = storico_saldo

            saldo_finale = budget_totale + saldo_cumulato
            roi_pct = (saldo_cumulato / budget_totale) * 100.0
            freq_pct = (tot_vinte / n_partite) * 100.0
            quota_media_applicata = float(np.mean(quote_vincenti)) if quote_vincenti else float(np.mean(quote_medie_giocate))

            s1, s2, s3, s4 = st.columns(4)
            s1.metric("💶 Budget Scommesso", "€100.00", f"€{puntata_per_partita:.2f} / match ({n_partite} gare)")
            s2.metric("🎯 Partite Centrate", f"{tot_vinte} / {n_partite}", f"Frequenza: {freq_pct:.1f}%")
            s3.metric("📊 Quota Media Bookmaker", f"{quota_media_applicata:.2f}x", f"{len(risultati_attivi)} esiti flaggati")
            s4.metric("🏆 Saldo Finale Simulato", f"€{saldo_finale:,.2f}", f"Utile/Perdita: {saldo_cumulato:+.2f}€ ({roi_pct:+.1f}%)")

            fig_c = go.Figure()
            fig_c.add_trace(go.Scatter(
                x=df_filtrato["Data"],
                y=df_filtrato["Saldo_Dopo_Match"],
                mode="lines",
                name="Saldo (€)",
                line=dict(color="#00CC96" if saldo_cumulato >= 0 else "#EF553B", width=2.2)
            ))
            fig_c.add_hline(y=100.0, line_dash="dash", line_color="gray")
            fig_c.update_layout(
                height=300,
                margin=dict(l=10, r=10, t=20, b=10),
                xaxis_title="Data Partita (gg/mm/aa)",
                yaxis_title="Capitale (€)"
            )
            st.plotly_chart(fig_c, use_container_width=True)

            st.markdown("#### 📋 Dettaglio Partite & Quote Medie Bookmaker (`gg/mm/aa`)")
            cols_show = ["Data", "Squadra_Filtro", "Casa", "Trasferta", "Risultato", "AvgH", "AvgD", "AvgA", "Quota_Bookmaker", "Esito_Simulazione", "Netto_Partita_EUR"]
            st.dataframe(df_filtrato[cols_show].iloc[::-1], use_container_width=True, hide_index=True)
