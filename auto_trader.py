from datetime import datetime, timezone
import json
import os
import ccxt
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"

# Paniere esteso: 32 Coppie Cripto ad alta liquidità
COPPIE = [
    # Major & Layer 1
    ("BTC/USD", "ETH/USD"),
    ("BTC/USD", "SOL/USD"),
    ("BTC/USD", "AVAX/USD"),
    ("BTC/USD", "ADA/USD"),
    ("ETH/USD", "SOL/USD"),
    ("ETH/USD", "AVAX/USD"),
    ("ETH/USD", "DOT/USD"),
    ("ETH/USD", "ADA/USD"),
    ("SOL/USD", "AVAX/USD"),
    ("SOL/USD", "NEAR/USD"),
    ("SOL/USD", "SUI/USD"),
    ("AVAX/USD", "NEAR/USD"),
    ("AVAX/USD", "DOT/USD"),
    ("ADA/USD", "XRP/USD"),
    ("ADA/USD", "DOT/USD"),
    ("XRP/USD", "XLM/USD"),
    # DeFi & Oracles
    ("LINK/USD", "DOT/USD"),
    ("LINK/USD", "UNI/USD"),
    ("LINK/USD", "AAVE/USD"),
    ("UNI/USD", "AAVE/USD"),
    ("UNI/USD", "SUSHI/USD"),
    ("AAVE/USD", "MKR/USD"),
    ("CRV/USD", "SNX/USD"),
    ("LDO/USD", "ETH/USD"),
    # Layer 2 & Scaling
    ("ARB/USD", "OP/USD"),
    ("ARB/USD", "POL/USD"),
    ("OP/USD", "POL/USD"),
    ("ARB/USD", "ETH/USD"),
    # AI, Gaming & Meme ad alto volume
    ("RENDER/USD", "FET/USD"),
    ("NEAR/USD", "FET/USD"),
    ("DOGE/USD", "SHIB/USD"),
    ("LTC/USD", "BCH/USD"),
]

TIMEFRAME = "15m"  # Candele a 15 minuti
FINESTRA = 48  # 48 candele da 15m = ultime 12 ore
SOGLIA_INGRESSO = 1.75  # Ingresso reattivo
SOGLIA_USCITA = 0.15  # Presa di profitto vicino alla media
STOP_LOSS_Z = 3.2  # Stop-loss statistico rapido
RANGE_LIMITE = 0.0015  # Range ±0,15% per esecuzione Maker
COMMISSIONE = 0.0010  # 0,10% commissione Maker simulata
ALLOCAZIONE_TRADE = 0.30  # 30% del capitale per ciclo (max 3 posizioni = 90%)
MAX_POSIZIONI = 3  # Fino a 3 cicli attivi contemporaneamente
VOLUME_MINIMO_USD = 10_000_000  # Filtro liquidità minimo 10M$ nelle 24h


def carica_wallet():
  if os.path.exists(WALLET_FILE):
    with open(WALLET_FILE, "r") as f:
      return json.load(f)
  return {
      "capitale_iniziale": 10000.0,
      "liquidita": 10000.0,
      "ordini_pendenti": [],
      "posizioni_aperte": [],
      "storico_chiusi": [],
      "log": [],
      "ultimo_aggiornamento": "",
  }


def salva_wallet(wallet):
  wallet["ultimo_aggiornamento"] = datetime.now(timezone.utc).strftime(
      "%Y-%m-%d %H:%M UTC"
  )
  with open(WALLET_FILE, "w") as f:
    json.dump(wallet, f, indent=2)


def aggiungi_log(wallet, msg):
  ts = datetime.now(timezone.utc).strftime("%d/%m %H:%M")
  wallet["log"].insert(0, f"[{ts}] {msg}")
  wallet["log"] = wallet["log"][:50]


def esegui_ciclo():
  wallet = carica_wallet()
  exchange = ccxt.kraken({"enableRateLimit": True})

  try:
    tickers = exchange.fetch_tickers()
  except Exception as e:
    aggiungi_log(wallet, f"Errore connessione Kraken: {e}")
    salva_wallet(wallet)
    return

  # Cache candele per evitare download duplicati sulle 32 coppie
  cache_ohlcv = {}

  def get_dati(simbolo, limite=FINESTRA + 20):
    if simbolo not in cache_ohlcv:
      raw = exchange.fetch_ohlcv(simbolo, timeframe=TIMEFRAME, limit=limite)
      cache_ohlcv[simbolo] = pd.DataFrame(
          raw, columns=["ts", "o", "h", "l", "c", "v"]
      )
    return cache_ohlcv[simbolo]

  # 1. Controlla esecuzione Ordini Limite pendenti nell'ultimo quarto d'ora
  nuovi_pendenti = []
  for ordine in wallet["ordini_pendenti"]:
    try:
      df_a = get_dati(ordine["simbolo_a"])
      df_b = get_dati(ordine["simbolo_b"])
      min_a, max_a = df_a["l"].iloc[-2:].min(), df_a["h"].iloc[-2:].max()
      min_b, max_b = df_b["l"].iloc[-2:].min(), df_b["h"].iloc[-2:].max()

      eseguito_a = (
          (min_a <= ordine["prezzo_limite_a"])
          if ordine["lato_a"] == "BUY"
          else (max_a >= ordine["prezzo_limite_a"])
      )
      eseguito_b = (
          (min_b <= ordine["prezzo_limite_b"])
          if ordine["lato_b"] == "BUY"
          else (max_b >= ordine["prezzo_limite_b"])
      )

      if eseguito_a and eseguito_b:
        costo_tot = ordine["valore_usd"] * 2
        comm = costo_tot * COMMISSIONE
        if wallet["liquidita"] >= (costo_tot + comm):
          wallet["liquidita"] -= costo_tot + comm
          ordine["commissioni_pagate"] = comm
          ordine["data_apertura"] = datetime.now(timezone.utc).strftime(
              "%Y-%m-%d %H:%M"
          )
          wallet["posizioni_aperte"].append(ordine)
          aggiungi_log(
              wallet,
              f"✅ ESEGUITO LIMITE {ordine['coppia']} ({ordine['direzione']})",
          )
      else:
        aggiungi_log(
            wallet,
            f"⌛ Ordine Limite scaduto fuori range per {ordine['coppia']}",
        )
    except Exception:
      pass

  wallet["ordini_pendenti"] = nuovi_pendenti

  # 2. Controlla chiusura Posizioni Aperte (Profitto o Stop-Loss)
  ancora_aperte = []
  for pos in wallet["posizioni_aperte"]:
    try:
      df_a = get_dati(pos["simbolo_a"])
      df_b = get_dati(pos["simbolo_b"])

      norm_a = (df_a["c"] / df_a["c"].iloc[0]) * 100
      norm_b = (df_b["c"] / df_b["c"].iloc[0]) * 100
      spread = norm_a - norm_b
      z = (
          spread.iloc[-1] - spread.rolling(FINESTRA).mean().iloc[-1]
      ) / spread.rolling(FINESTRA).std().iloc[-1]

      prezzo_att_a = df_a["c"].iloc[-1]
      prezzo_att_b = df_b["c"].iloc[-1]

      chiudi = False
      motivo = ""
      if abs(z) >= STOP_LOSS_Z:
        chiudi = True
        motivo = f"STOP-LOSS (Z={z:.2f})"
      elif pos["direzione"] == "SHORT_SPREAD" and z <= SOGLIA_USCITA:
        chiudi = True
        motivo = f"PROFITTO (Z={z:.2f})"
      elif pos["direzione"] == "LONG_SPREAD" and z >= -SOGLIA_USCITA:
        chiudi = True
        motivo = f"PROFITTO (Z={z:.2f})"

      if chiudi:
        pnl_a = (
            (prezzo_att_a - pos["prezzo_limite_a"]) * pos["qty_a"]
            if pos["lato_a"] == "BUY"
            else (pos["prezzo_limite_a"] - prezzo_att_a) * pos["qty_a"]
        )
        pnl_b = (
            (prezzo_att_b - pos["prezzo_limite_b"]) * pos["qty_b"]
            if pos["lato_b"] == "BUY"
            else (pos["prezzo_limite_b"] - prezzo_att_b) * pos["qty_b"]
        )
        comm_uscita = (pos["valore_usd"] * 2) * COMMISSIONE
        pnl_netto = pnl_a + pnl_b - comm_uscita - pos.get("commissioni_pagate", 0)

        wallet["liquidita"] += (pos["valore_usd"] * 2) + pnl_netto
        wallet["storico_chiusi"].insert(
            0,
            {
                "Coppia": pos["coppia"],
                "Direzione": pos["direzione"],
                "Motivo": motivo,
                "PnL Netto ($)": round(pnl_netto, 2),
                "Rendimento %": round(
                    (pnl_netto / (pos["valore_usd"] * 2)) * 100, 2
                ),
                "Chiusura": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M"
                ),
            },
        )
        aggiungi_log(
            wallet, f"💰 CHIUSO {pos['coppia']} [{motivo}]: {pnl_netto:+.2f}$"
        )
      else:
        ancora_aperte.append(pos)
    except Exception:
      ancora_aperte.append(pos)

  wallet["posizioni_aperte"] = ancora_aperte

  # 3. Scansione delle 32 coppie (fino a MAX_POSIZIONI contemporanee)
  coppie_attive = {p["coppia"] for p in wallet["posizioni_aperte"]}
  coppie_cointegrate = 0
  nuovi_ordini_piazzati = 0

  for sym_a, sym_b in COPPIE:
    if (
        len(wallet["posizioni_aperte"]) + len(wallet["ordini_pendenti"])
        >= MAX_POSIZIONI
    ):
      break

    nome_coppia = f"{sym_a} vs {sym_b}"
    if nome_coppia in coppie_attive:
      continue
    if sym_a not in tickers or sym_b not in tickers:
      continue

    vol_a = (tickers[sym_a].get("quoteVolume") or 0) * tickers[sym_a]["last"]
    vol_b = (tickers[sym_b].get("quoteVolume") or 0) * tickers[sym_b]["last"]
    if vol_a < VOLUME_MINIMO_USD or vol_b < VOLUME_MINIMO_USD:
      continue

    try:
      df_a = get_dati(sym_a)
      df_b = get_dati(sym_b)
      if len(df_a) < FINESTRA + 5 or len(df_b) < FINESTRA + 5:
        continue

      _, p_val, _ = coint(df_a["c"], df_b["c"])
      if p_val >= 0.05:
        continue

      coppie_cointegrate += 1
      norm_a = (df_a["c"] / df_a["c"].iloc[0]) * 100
      norm_b = (df_b["c"] / df_b["c"].iloc[0]) * 100
      spread = norm_a - norm_b
      z = (
          spread.iloc[-1] - spread.rolling(FINESTRA).mean().iloc[-1]
      ) / spread.rolling(FINESTRA).std().iloc[-1]

      pa = df_a["c"].iloc[-1]
      pb = df_b["c"].iloc[-1]
      valore_gamba = (wallet["capitale_iniziale"] * ALLOCAZIONE_TRADE) / 2

      if wallet["liquidita"] < (valore_gamba * 2.05):
        break

      if z > SOGLIA_INGRESSO:
        lim_a = round(pa * (1 + RANGE_LIMITE), 5)
        lim_b = round(pb * (1 - RANGE_LIMITE), 5)
        wallet["ordini_pendenti"].append({
            "coppia": nome_coppia,
            "direzione": "SHORT_SPREAD",
            "simbolo_a": sym_a,
            "simbolo_b": sym_b,
            "lato_a": "SELL",
            "lato_b": "BUY",
            "prezzo_limite_a": lim_a,
            "prezzo_limite_b": lim_b,
            "qty_a": valore_gamba / lim_a,
            "qty_b": valore_gamba / lim_b,
            "valore_usd": valore_gamba,
            "z_ingresso": round(z, 2),
        })
        aggiungi_log(
            wallet,
            f"📌 ORDINE LIMITE {nome_coppia} (Z={z:.2f}, p={p_val:.3f})",
        )
        nuovi_ordini_piazzati += 1
      elif z < -SOGLIA_INGRESSO:
        lim_a = round(pa * (1 - RANGE_LIMITE), 5)
        lim_b = round(pb * (1 + RANGE_LIMITE), 5)
        wallet["ordini_pendenti"].append({
            "coppia": nome_coppia,
            "direzione": "LONG_SPREAD",
            "simbolo_a": sym_a,
            "simbolo_b": sym_b,
            "lato_a": "BUY",
            "lato_b": "SELL",
            "prezzo_limite_a": lim_a,
            "prezzo_limite_b": lim_b,
            "qty_a": valore_gamba / lim_a,
            "qty_b": valore_gamba / lim_b,
            "valore_usd": valore_gamba,
