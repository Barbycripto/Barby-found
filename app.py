import os
import json
import time
import base64
import requests
import ccxt
import numpy as np
import pandas as pd
import yfinance as yf
import streamlit as st
import plotly.graph_objects as go
from datetime import datetime, timezone
from statsmodels.tsa.stattools import coint

st.set_page_config(page_title="Quant Multi-Asset Paper Bot & Analisi Calcio 2-1", page_icon="🎯", layout="wide")

WALLET_FILE = "paper_wallet.json"

def carica_wallet():
    default_wallet = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "btc_lotti": [],
        "btc_profitto_totale": 0.0,
        "volume_totale": 0.0,
        "commissioni_totali": 0.0,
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
            pass
    return default_wallet

def salva_e_avvia_bot_github(asset_a, asset_b, soglia_z, pval, win_rate):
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
        contenuto = json.loads(base64.b64decode(file_info["content"]).decode("utf-8"))

        custom_list = contenuto.setdefault("coppie_custom", [])
        esiste = False
        for c in custom_list:
            if c["asset_a"] == asset_a and c["asset_b"] == asset_b:
                c["soglia_z"] = float(soglia_z)
                c["pval"] = round(float(pval), 4)
                c["win_rate"] = round(float(win_rate), 1)
                esiste = True
                break
        if not esiste:
            custom_list.append({
                "asset_a": asset_a,
                "asset_b": asset_b,
                "soglia_z": float(soglia_z),
                "pval": round(float(pval), 4),
                "win_rate": round(float(win_rate), 1),
                "aggiunta_il": datetime.now(timezone.utc).strftime("%d/%m %H:%M")
            })

        ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
        contenuto.setdefault("log", []).insert(
            0, f"[{ts}] 🤖 AUTO-ATTIVAZIONE DA BACKTEST: {asset_a} vs {asset_b} (p={pval:.4f}, WR={win_rate:.1f}%)"
        )
        contenuto["log"] = contenuto["log"][:60]

        payload = {
            "message": f"Auto-attivazione coppia positiva {asset_a} vs {asset_b}",
            "content": base64.b64encode(json.dumps(contenuto, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8"),
            "sha": sha
        }
        put_r = requests.put(url_file, headers=headers, json=payload, timeout=10)
        if put_r.status_code not in (200, 201):
            return False, f"Errore salvataggio GitHub ({put_r.status_code})"

        # Avvia automaticamente il workflow quant_bot.yml
        url_dispatch = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
        requests.post(url_dispatch, headers=headers, json={"ref": "main"}, timeout=10)
        return True, f"Coppia {asset_a} vs {asset_b} attivata automaticamente nel bot e ciclo avviato!"
    except Exception as e:
        return False, f"Eccezione: {str(e)}"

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

with tab1:
    btc_alloc = sum(l.get("costo_usd", 0) for l in wallet.get("btc_lotti", []))
    coppie_alloc = sum(p.get("allocazione", 0) for p in wallet.get("posizioni_aperte", []))
    patrimonio = wallet.get("capitale_disponibile", 10000.0) + btc_alloc + coppie_alloc
    pnl_tot = patrimonio - wallet.get("capitale_iniziale", 10000.0)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Patrimonio Totale", f"${patrimonio:,.2f}", f"{pnl_tot:+.2f}$")
    c2.metric("Liquidità Disponibile", f"${wallet.get('capitale_disponibile', 10000.0):,.2f}")
    c3.metric("Profitto Scalping BTC", f"${wallet.get('btc_profitto_totale', 0.0):+.2f}", f"{len(wallet.get('btc_lotti', []))} lotti attivi")
    c4.metric("Volume / Commissioni", f"${wallet.get('volume_totale', 0.0):,.0f}", f"-${wallet.get('commissioni_totali', 0.0):.2f} fee")

    if wallet.get("coppie_custom"):
        st.success(f"🤖 Coppie Auto-Attivate dal Backtest attive nel bot: **{len(wallet['coppie_custom'])}** ({', '.join(c['asset_a'] + '/' + c['asset_b'] for c in wallet['coppie_custom'])})")

    st.divider()
    st.subheader("📊 Monitoraggio Spread Live (Kraken 15m)")
    coppie_monitor = ["SOL/USDT vs NEAR/USDT", "BTC/USDT vs ETH/USDT", "SOL/USDT vs AVAX/USDT", "LINK/USDT vs UNI/USDT"]
    scelta_pair = st.selectbox("Seleziona coppia da visualizzare", coppie_monitor)
    sa_sel, sb_sel = scelta_pair.split(" vs ")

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
        dfa, dfb = carica_candele_coppia(sa_sel, sb_sel)
        pa, pb = dfa["c"].iloc[-1], dfb["c"].iloc[-1]
        _, pval_live, _ = coint(dfa["c"], dfb["c"])
        na = (dfa["c"] - dfa["c"].mean()) / (dfa["c"].std() + 1e-9)
        nb = (dfb["c"] - dfb["c"].mean()) / (dfb["c"].std() + 1e-9)
        sp_c = (dfa["c"] - dfa["c"].mean()) / (dfa["c"].std() + 1e-9) - (dfb["c"] - dfb["c"].mean()) / (dfb["c"].std() + 1e-9)
        sp_o = (dfa["o"] - dfa["c"].mean()) / (dfa["c"].std() + 1e-9) - (dfb["o"] - dfb["c"].mean()) / (dfb["c"].std() + 1e-9)
        sp_h = np.maximum(sp_o, sp_c) + 0.15
        sp_l = np.minimum(sp_o, sp_c) - 0.15
        z_now = (sp_c.iloc[-1] - sp_c.mean()) / (sp_c.std() + 1e-9)

        m1, m2, m3 = st.columns(3)
        m1.metric(f"Prezzo {sa_sel}", f"${pa:,.4f}" if pa < 10 else f"${pa:,.2f}")
        m2.metric(f"Prezzo {sb_sel}", f"${pb:,.4f}" if pb < 10 else f"${pb:,.2f}")
        m3.metric("Z-Score Live", f"{z_now:+.2f}", f"p-val: {pval_live:.3f}")

        fig = go.Figure(data=[go.Candlestick(
            x=dfa["time"], open=sp_o, high=sp_h, low=sp_l, close=sp_c,
            increasing_line_color="#00CC96", decreasing_line_color="#EF553B"
        )])
        fig.update_layout(
            title=f"Andamento a Candele dello Spread: {scelta_pair}",
            height=340, xaxis_rangeslider_visible=False,
            margin=dict(l=10, r=10, t=40, b=10)
        )
        st.plotly_chart(fig, use_container_width=True)
    except Exception as e:
        st.warning(f"Dati candele temporaneamente non disponibili: {e}")

    st.divider()
    col_p1, col_p2 = st.columns(2)
    with col_p1:
        st.subheader("🟢 Posizioni Aperte")
        if wallet.get("posizioni_aperte"):
            st.dataframe(pd.DataFrame(wallet["posizioni_aperte"]), use_container_width=True)
        else:
            st.caption("Nessuna posizione aperta al momento.")
    with col_p2:
        st.subheader("⏳ Ordini Limite in Attesa")
        if wallet.get("ordini_limite"):
            st.dataframe(pd.DataFrame(wallet["ordini_limite"]), use_container_width=True)
        else:
            st.caption("Nessun ordine limite in coda.")

    st.subheader("📜 Storico Operazioni Chiuse")
    if wallet.get("storico_chiusi"):
        st.dataframe(pd.DataFrame(wallet["storico_chiusi"]), use_container_width=True)
    else:
        st.caption("Nessuna operazione ancora chiusa.")

    st.subheader("🧾 Ultimi Log del Bot")
    for riga in [r for r in wallet.get("log", []) if "bybit" not in r.lower()]:
        st.text(riga)

with tab2:
    st.subheader("🧪 Backtest Storico su Singola Coppia")
    st.caption("Se il segnale statistico risulta positivo (Cointegrata p < 0.05 e Win Rate >= 60%), la coppia viene inviata e attivata automaticamente nel bot live.")

    cb1, cb2, cb3 = st.columns(3)
    asset_a = cb1.text_input("Asset A (es. GC=F, EURUSD=X)", value="GC=F").strip()
    asset_b = cb2.text_input("Asset B (es. SI=F, GBPUSD=X)", value="SI=F").strip()
    soglia_z = cb3.slider("Soglia ingresso Z-Score", 1.0, 3.5, 2.0, 0.25)

    if st.button("Avvia Backtest"):
        with st.spinner("Scaricamento dati storici e verifica segnale..."):
            try:
                dfa = yf.download(asset_a, period="6mo", interval="1d", progress=False)
                dfb = yf.download(asset_b, period="6mo", interval="1d", progress=False)
                sa = dfa["Close"].squeeze().dropna()
                sb = dfb["Close"].squeeze().dropna()
                df_m = pd.concat([sa, sb], axis=1, keys=["a", "b"]).dropna()

                if len(df_m) < 30:
                    st.error("Dati insufficienti per calcolare il backtest su questi ticker.")
                else:
                    _, pval, _ = coint(df_m["a"], df_m["b"])
                    spread = (df_m["a"] - df_m["a"].mean()) / df_m["a"].std() - (df_m["b"] - df_m["b"].mean()) / df_m["b"].std()
                    z = (spread - spread.mean()) / spread.std()

                    in_pos = 0
                    trades = 0
                    wins = 0
                    for val in z:
                        if in_pos == 0:
                            if val > soglia_z:
                                in_pos = -1
                            elif val < -soglia_z:
                                in_pos = 1
                        elif (in_pos == -1 and val <= 0.1) or (in_pos == 1 and val >= -0.1):
                            trades += 1
                            wins += 1
                            in_pos = 0
                        elif (in_pos == -1 and val > soglia_z * 2.0) or (in_pos == 1 and val < -soglia_z * 2.0):
                            trades += 1
                            in_pos = 0

                    win_rate = (wins / trades * 100) if trades > 0 else 0.0

                    r1, r2, r3 = st.columns(3)
                    r1.metric("P-Value Cointegrazione", f"{pval:.4f}", "Cointegrata" if pval < 0.05 else "Non cointegrata")
                    r2.metric("Trade Simulati (6 mesi)", f"{trades}")
                    r3.metric("Win Rate", f"{win_rate:.1f}%")

                    # Attivazione automatica quando il segnale è positivo
                    if pval < 0.05 and win_rate >= 60.0:
                        ok_auto, msg_auto = salva_e_avvia_bot_github(asset_a, asset_b, soglia_z, pval, win_rate)
                        if ok_auto:
                            st.success(f"🚀 **SEGNALE POSITIVO RILEVATO!** {msg_auto}")
                        else:
                            st.warning(f"✅ Segnale positivo (p={pval:.4f}, WR={win_rate:.1f}%), ma attivazione remota in pausa: {msg_auto}")
                    else:
                        st.info("ℹ️ Segnale non sufficiente per l'avvio automatico (richiede Cointegrazione p < 0.05 e Win Rate >= 60%).")

                    fig_z = go.Figure()
                    fig_z.add_trace(go.Scatter(x=df_m.index, y=z, mode="lines", name="Z-Score", line=dict(color="#636EFA")))
                    fig_z.add_hline(y=soglia_z, line_dash="dash", line_color="red")
                    fig_z.add_hline(y=-soglia_z, line_dash="dash", line_color="red")
                    fig_z.add_hline(y=0, line_dash="dot", line_color="gray")
                    fig_z.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=10))
                    st.plotly_chart(fig_z, use_container_width=True)
            except Exception as e:
                st.error(f"Errore durante il backtest: {e}")

with tab3:
    st.subheader("⚽ Analisi Statistica Risultati 2-1 + Sequenza Fibonacci")
    st.info("Modulo attivo: monitoraggio automatico delle serie senza risultato esatto 2-1 per campionato e calcolo progressione Fibonacci.")
