from datetime import datetime, timezone
import json
import os
import ccxt
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"

# Configurazione Target ~0,20% giornaliero medio (Area Test)
COPPIE = [
    ("BTC/USD", "ETH/USD"),
    ("ETH/USD", "SOL/USD"),
    ("SOL/USD", "AVAX/USD"),
    ("LINK/USD", "DOT/USD"),
    ("ADA/USD", "XRP/USD"),
    ("BTC/USD", "SOL/USD"),
    ("ETH/USD", "LINK/USD"),
    ("AVAX/USD", "NEAR/USD"),
]

TIMEFRAME = "15m"  # Candele a 15 minuti per maggiore frequenza
FINESTRA = 48  # 48 candele da 15m = ultime 12 ore
SOGLIA_INGRESSO = 1.75  # Ingresso più reattivo
SOGLIA_USCITA = 0.15  # Presa di profitto vicino alla media
STOP_LOSS_Z = 3.2  # Stop-loss statistico rapido
RANGE_LIMITE = 0.0015  # Range ±0,15% per esecuzione Maker
COMMISSIONE = 0.0010  # 0,10% commissione Maker simulata
ALLOCAZIONE_TRADE = 0.40  # 40% del capitale totale per ciclo (20% per gamba)
VOLUME_MINIMO_USD = 15_000_000  # Filtro liquidità minimo 15M$ nelle 24h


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
  wallet["log"] = wallet["log"][:40]


def esegui_ciclo():
  wallet = carica_wallet()
  exchange = ccxt.kraken({"enableRateLimit": True})

  try:
    tickers = exchange.fetch_tickers()
  except Exception as e:
    aggiungi_log(wallet, f"Errore connessione Kraken: {e}")
    salva_wallet(wallet)
    return

  # 1. Controlla esecuzione Ordini Limite pendenti nell'ultima ora (candele 15m)
  nuovi_pendenti = []
  for ordine in wallet["ordini_pendenti"]:
    try:
      ohlcv = exchange.fetch_ohlcv(
          ordine["simbolo_a"], timeframe="15m", limit=4
      )
      ohlcv_b = exchange.fetch_ohlcv(
          ordine["simbolo_b"], timeframe="15m", limit=4
      )
      min_a = min(c[3] for c in ohlcv)
      max_a = max(c[2] for c in ohlcv)
      min_b = min(c[3] for c in ohlcv_b)
      max_b = max(c[2] for c in ohlcv_b)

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
      df_a = pd.DataFrame(
          exchange.fetch_ohlcv(
              pos["simbolo_a"], timeframe=TIMEFRAME, limit=FINESTRA + 10
          ),
          columns=["ts", "o", "h", "l", "c", "v"],
      )
      df_b = pd.DataFrame(
          exchange.fetch_ohlcv(
              pos["simbolo_b"], timeframe=TIMEFRAME, limit=FINESTRA + 10
          ),
          columns=["ts", "o", "h", "l", "c", "v"],
      )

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

  # 3. Scansione nuove opportunità (max 2 posizioni contemporanee)
  if len(wallet["posizioni_aperte"]) < 2:
    coppie_attive = {p["coppia"] for p in wallet["posizioni_aperte"]}
    for sym_a, sym_b in COPPIE:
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
        df_a = pd.DataFrame(
            exchange.fetch_ohlcv(
                sym_a, timeframe=TIMEFRAME, limit=FINESTRA + 20
            ),
            columns=["ts", "o", "h", "l", "c", "v"],
        )
        df_b = pd.DataFrame(
            exchange.fetch_ohlcv(
                sym_b, timeframe=TIMEFRAME, limit=FINESTRA + 20
            ),
            columns=["ts", "o", "h", "l", "c", "v"],
        )

        _, p_val, _ = coint(df_a["c"], df_b["c"])
        if p_val >= 0.05:
          continue

        norm_a = (df_a["c"] / df_a["c"].iloc[0]) * 100
        norm_b = (df_b["c"] / df_b["c"].iloc[0]) * 100
        spread = norm_a - norm_b
        z = (
            spread.iloc[-1] - spread.rolling(FINESTRA).mean().iloc[-1]
        ) / spread.rolling(FINESTRA).std().iloc[-1]

        pa = df_a["c"].iloc[-1]
        pb = df_b["c"].iloc[-1]
        valore_gamba = (wallet["liquidita"] * ALLOCAZIONE_TRADE) / 2

        if valore_gamba < 100:
          break

        if z > SOGLIA_INGRESSO:
          lim_a = round(pa * (1 + RANGE_LIMITE), 4)
          lim_b = round(pb * (1 - RANGE_LIMITE), 4)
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
              f"📌 NUOVO ORDINE LIMITE {nome_coppia} (Z={z:.2f}, p={p_val:.3f})",
          )
          break
        elif z < -SOGLIA_INGRESSO:
          lim_a = round(pa * (1 - RANGE_LIMITE), 4)
          lim_b = round(pb * (1 + RANGE_LIMITE), 4)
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
              "z_ingresso": round(z, 2),
          })
          aggiungi_log(
              wallet,
              f"📌 NUOVO ORDINE LIMITE {nome_coppia} (Z={z:.2f}, p={p_val:.3f})",
          )
          break
      except Exception:
        continue

  if not wallet["ordini_pendenti"] and not wallet["posizioni_aperte"]:
    aggiungi_log(
        wallet, "Scansione 8 coppie (15m) completata: nessun Z-Score > 1.75"
    )

  salva_wallet(wallet)


if __name__ == "__main__":
  esegui_ciclo()
