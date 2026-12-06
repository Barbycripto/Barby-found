import os
import json
import base64
import requests
import ccxt
import yfinance as yf
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.tsa.stattools import coint

st.set_page_config(page_title="Quant Multi-Asset Paper Bot", page_icon="🎯", layout="wide")

WALLET_FILE = "paper_wallet.json"

def carica_wallet():
    default_wallet = {
        "capitale_iniziale": 10000.0,
        "capitale_disponibile": 10000.0,
        "profit_vault": 0.0,
        "profitto_btc_totale": 0.0,
        "profitto_coppie_totale": 0.0,
        "volume_totale": 0.0,
        "commissioni_totali": 0.0,
        "btc_lotti": [],
        "posizioni_aperte": [],
        "ordini_limite": [],
        "storico_chiusi": [],
        "coppie_custom": [],
        "log": [],
        "ultimo_aggiornamento": "In attesa del primo ciclo"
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

def salva_coppia_su_github(sa, sb, soglia_z, pval, win_rate):
    token = st.secrets.get("GITHUB_TOKEN", "")
    repo = st.secrets.get("GITHUB_REPO", "Barbycripto/Barby-found")
    if not token:
        return False, "Token GitHub non configurato nei Secrets di Streamlit."
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    url_file = f"https://api.github.com/repos/{repo}/contents/{WALLET_FILE}"
    try:
        r = requests.get(url_file, headers=headers, timeout=10)
        if r.status_code != 200:
            return False, f"Errore lettura wallet su GitHub ({r.status_code})"
        content_json = r.json()
        sha = content_json["sha"]
        wallet_remoto = json.loads(base64.b64decode(content_json["content"]).decode("utf-8"))

        custom_list = wallet_remoto.get("coppie_custom", [])
        custom_list = [c for c in custom_list if not (c["asset_a"] == sa and c["asset_b"] == sb)]
        custom_list.insert(0, {
            "asset_a": sa,
            "asset_b": sb,
            "soglia_z": float(soglia_z),
            "pval": round(float(pval), 4),
            "win_rate": round(float(win_rate), 1)
        })
        wallet_remoto["coppie_custom"] = custom_list[:20]

        encoded = base64.b64encode(json.dumps(wallet_remoto, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        put_res = requests.put(
            url_file,
            headers=headers,
            json={
                "message": f"Auto-attivazione coppia positiva {sa} vs {sb}",
                "content": encoded,
                "sha": sha
            },
            timeout=10
        )
        if put_res.status_code not in (200, 201):
            return False, f"Errore salvataggio coppia ({put_res.status_code})"

        # Avvia workflow quant_bot.yml
        wf_url = f"https://api.github.com/repos/{repo}/actions/workflows/quant_bot.yml/dispatches"
        requests.post(wf_url, headers=headers, json={"ref": "main"}, timeout=10)
        return True, f"Coppia {sa} vs {sb} attivata automaticamente e bot avviato!"
    except Exception as e:
        return False, f"Errore connessione: {str(e)[:60]}"

col_title, col_btn = st.columns([4, 1])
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
    st.caption(f"Ultimo aggiornamento bot: **{wallet.get('ultimo_aggiornamento', '')}** | Il capitale iniziale continua a lavorare mentre i profitti netti vengono isolati nella Cassaforte.")

    cap_iniziale = float(wallet.get("capitale_iniziale", 10000.0))
    cap_disp = float(wallet.get("capitale_disponibile", 10000.0))
    profit_vault = float(wallet.get("profit_vault", 0.0))
    btc_impegnato = sum(float(l.get("costo_usd", 0.0)) for l in wallet.get("btc_lotti", []))
    coppie_impegnate = sum(float(p.get("allocazione", 0.0)) for p in wallet.get("posizioni_aperte", []))
    capitale_operativo_tot = cap_disp + btc_impegnato + coppie_impegnate
    patrimonio_complessivo = capitale_operativo_tot + profit_vault

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💼 Capitale Operativo", f"${capitale_operativo_tot:,.2f}", f"Liquido: ${cap_disp:,.2f}")
    k2.metric("🏦 Cassaforte Profitti (Isolati)", f"${profit_vault:,.2f}", f"+{(profit_vault / cap_iniziale * 100):.2f}% protetto")
    k3.metric("💎 Patrimonio Complessivo", f"${patrimonio_complessivo:,.2f}", f"Base: ${cap_iniziale:,.0f}")
    k4.metric("⚡ Volume / Commissioni", f"${wallet.get('volume_totale', 0.0):,.0f}", f"Fee: ${wallet.get('commissioni_totali', 0.0):.2f}")

    st.divider()

    # Sezione Scalper BTC
    st.subheader("⚡ Modulo BTC Scalper (Capitale Fisso + Profitto in Cassaforte)")
    lotti_btc = wallet.get("btc_lotti", [])
    sc1, sc2, sc3 = st.columns(3)
    sc1.metric("Lotti BTC Attivi", f"{len(lotti_btc)} / 5", f"${btc_impegnato:,.0f} al lavoro")
    sc2.metric("Profitto Storico BTC", f"${wallet.get('profitto_btc_totale', 0.0):,.2f}")
    sc3.metric("Stato Cassaforte", "Attiva (100% utili netti)", "Capitale non composto")

    if lotti_btc:
        st.dataframe(pd.DataFrame(lotti_btc), use_container_width=True, hide_index=True)
    else:
        st.info("Nessun lotto BTC aperto in questo istante; il bot aprirà al prossimo ciclo.")

    st.divider()

    # Grafico Spread Live Kraken
    st.subheader("📊 Grafico Spread Live (Kraken 15m)")
    c_sel1, c_sel2 = st.columns(2)
    sym_a = c_sel1.selectbox("Asset A (Crypto)", ["SOL/USDT", "ETH/USDT", "AVAX/USDT", "LINK/USDT", "SUI/USDT"], index=0)
    sym_b = c_sel2.selectbox("Asset B (Crypto)", ["NEAR/USDT", "SOL/USDT", "ARB/USDT", "UNI/USDT", "APT/USDT"], index=0)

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
        dfa, dfb = carica_candele_coppia(sym_a, sym_b)
        ratio_o = dfa["o"] / dfb["o"]
        ratio_h = dfa["h"] / dfb["l"]
        ratio_l = dfa["l"] / dfb["h"]
        ratio_c = dfa["c"] / dfb["c"]
        mean_r = ratio_c.rolling(20).mean().bfill()
        std_r = ratio_c.rolling(20).std().bfill().replace(0, 1e-6)

        zo = (ratio_o - mean_r) / std_r
        zh = (ratio_h - mean_r) / std_r
        zl = (ratio_l - mean_r) / std_r
        zc = (ratio_c - mean_r) / std_r
        _, pval_live, _ = coint(dfa["c"], dfb["c"])

        m1, m2, m3 = st.columns(3)
        m1.metric(f"Prezzo {sym_a}", f"${dfa['c'].iloc[-1]:,.4f}")
        m2.metric(f"Prezzo {sym_b}", f"${dfb['c'].iloc[-1]:,.4f}")
        m3.metric("Z-Score Live", f"{zc.iloc[-1]:+.2f}", f"p-val: {pval_live:.3f}")

        fig_candle = go.Figure(data=[go.Candlestick(
            x=dfa["time"], open=zo, high=zh, low=zl, close=zc, name="Spread Z-Score"
        )])
        fig_candle.update_layout(
            title=f"Andamento a Candele dello Spread: {sym_a} vs {sym_b}",
            xaxis_rangeslider_visible=False,
            height=340,
            margin=dict(l=10, r=10, t=40, b=10)
        )
        st.plotly_chart(fig_candle, use_container_width=True)
    except Exception as e:
        st.warning(f"Impossibile caricare il grafico live al momento: {str(e)[:80]}")

    st.divider()

    col_open, col_lim = st.columns(2)
    with col_open:
        st.subheader("🟢 Posizioni Aperte (Coppie)")
        if wallet.get("posizioni_aperte"):
            st.dataframe(pd.DataFrame(wallet["posizioni_aperte"]), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessuna posizione aperta al momento.")

    with col_lim:
        st.subheader("⏳ Ordini Limite in Attesa")
        if wallet.get("ordini_limite"):
            st.dataframe(pd.DataFrame(wallet["ordini_limite"]), use_container_width=True, hide_index=True)
        else:
            st.caption("Nessun ordine limite in coda.")

    st.subheader("📜 Storico Operazioni Chiuse (e Versamenti in Cassaforte)")
    if wallet.get("storico_chiusi"):
        st.dataframe(pd.DataFrame(wallet["storico_chiusi"]), use_container_width=True, hide_index=True)
    else:
        st.caption("Nessuna operazione ancora chiusa.")

    st.subheader("🧾 Ultimi Log del Bot")
    log_puliti = [r for r in wallet.get("log", []) if "bybit" not in r.lower()]
    for riga in log_puliti[:25]:
        st.text(riga)

with tab2:
    st.subheader("🧪 Backtest Storico su Singola Coppia")
    b1, b2, b3 = st.columns(3)
    asset_a = b1.text_input("Asset A (es. GC=F, EURUSD=X)", value="EURUSD=X")
    asset_b = b2.text_input("Asset B (es. SI=F, GBPUSD=X)", value="GBPUSD=X")
    soglia_z = b3.slider("Soglia ingresso Z-Score", min_value=1.0, max_value=3.0, value=2.0, step=0.1)

    if st.button("Avvia Backtest"):
        with st.spinner("Analisi storica in corso..."):
            try:
                dfa = yf.download(asset_a, period="6mo", interval="1h", progress=False)
                dfb = yf.download(asset_b, period="6mo", interval="1h", progress=False)
                ca = dfa["Close"].iloc[:, 0] if isinstance(dfa["Close"], pd.DataFrame) else dfa["Close"]
                cb = dfb["Close"].iloc[:, 0] if isinstance(dfb["Close"], pd.DataFrame) else dfb["Close"]
                df_bt = pd.DataFrame({"a": ca, "b": cb}).dropna()

                if len(df_bt) < 50:
                    st.error("Dati storici insufficienti per uno o entrambi i ticker.")
                else:
                    _, pval_bt, _ = coint(df_bt["a"], df_bt["b"])
                    ratio_bt = df_bt["a"] / df_bt["b"]
                    z_bt = ((ratio_bt - ratio_bt.rolling(30).mean()) / ratio_bt.rolling(30).std()).dropna()

                    in_pos = False
                    side = 0
                    trades = 0
                    wins = 0
                    for z in z_bt:
                        if not in_pos:
                            if z >= soglia_z:
                                in_pos = True
                                side = -1
                            elif z <= -soglia_z:
                                in_pos = True
                                side = 1
                        else:
                            if (side == -1 and z <= 0.0) or (side == 1 and z >= 0.0):
                                in_pos = False
                                trades += 1
                                wins += 1

                    win_rate = (wins / trades * 100.0) if trades > 0 else 0.0
                    r1, r2, r3 = st.columns(3)
                    r1.metric("P-Value Cointegrazione", f"{pval_bt:.4f}", "Cointegrata" if pval_bt < 0.05 else "Non cointegrata")
                    r2.metric("Trade Simulati (6 mesi)", f"{trades}")
                    r3.metric("Win Rate", f"{win_rate:.1f}%")

                    if pval_bt < 0.05 and win_rate >= 60.0 and trades > 0:
                        ok, msg = salva_coppia_su_github(asset_a, asset_b, soglia_z, pval_bt, win_rate)
                        if ok:
                            st.success(f"✅ Segnale Statistico Positivo! {msg}")
                        else:
                            st.warning(f"✅ Segnale Statistico Positivo rilevato (p={pval_bt:.4f}, Win Rate={win_rate:.1f}%). Per l'invio automatico al bot: {msg}")
                    else:
                        st.info("ℹ️ Coppia non inviata al bot automatico (richiede Cointegrazione p < 0.05 e Win Rate ≥ 60%).")

                    fig_bt = go.Figure()
                    fig_bt.add_trace(go.Scatter(x=z_bt.index, y=z_bt, mode="lines", name="Z-Score", line=dict(color="#636EFA")))
                    fig_bt.add_hline(y=soglia_z, line_dash="dash", line_color="red")
                    fig_bt.add_hline(y=-soglia_z, line_dash="dash", line_color="red")
                    fig_bt.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=10))
                    st.plotly_chart(fig_bt, use_container_width=True)
            except Exception as e:
                st.error(f"Errore durante il backtest: {e}")

with tab3:
    st.subheader("⚽ Statistiche Risultato Esatto 2-1 & Livelli Fibonacci")
    st.info("Modulo statistico 2-1 attivo in sincronia con il bot automatico di alert.")
