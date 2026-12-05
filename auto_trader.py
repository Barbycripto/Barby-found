import json
import os
from datetime import datetime, timezone
import ccxt
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint

WALLET_FILE = "paper_wallet.json"
CAPITALE_INIZIALE = 10000.0
RANGE_PCT = 0.0025  # 0.25% range di acquisto/vendita per ordini Limite
COMMISSIONE = 0.0025  # 0.25% commissione realistica Kraken
VOLUME_MIN_24H = 20_000_000  # 20 milioni $ volume minimo 24h
SOGLIA_Z_IN = 2.0
SOGLIA_Z_OUT = 0.2
STOP_LOSS_Z = 3.5
FINESTRA = 48

COPPIE_ALTO_VOLUME = [
    ("BTC/USD", "ETH/USD"),
    ("ETH/USD", "SOL/USD"),
    ("SOL/USD", "AVAX/USD"),
    ("LINK/USD", "UNI/USD"),
]


def carica_wallet():
  if os.path.exists(WALLET_FILE):
    with open(WALLET_FILE, "r", encoding="utf-8") as f:
      return json.load(f)
  return {
      "saldo_usdt": CAPITALE_INIZIALE,
      "capitale_iniziale": CAPITALE_INIZIALE,
      "ultimo_aggiornamento": None,
      "ordini_limite_attivi": [],
      "posizioni_aperte": [],
      "storico_operazioni": [],
      "log_esecuzioni": [],
  }


def salva_wallet(wallet):
  wallet["ultimo_aggiornamento"] = datetime.now(timezone.utc).strftime(
      "%Y-%m-%d %H:%M UTC"
  )
  with open(WALLET_FILE, "w", encoding="utf-8") as f:
    json.dump(wallet, f, indent=2, ensure_ascii=False)


def esegui_ciclo():
  wallet = carica_wallet()
  exchange = ccxt.kraken({"enableRateLimit": True})
  tickers = exchange.fetch_tickers(
      ["BTC/USD", "ETH/USD", "SOL/USD", "AVAX/USD", "LINK/USD", "UNI/USD"]
  )

  # 1. Verifica esecuzione ordini Limite piazzati nell'ora precedente
  nuovi_ordini_attivi = []
  for ordine in wallet["ordini_limite_attivi"]:
    sym_a = ordine["pair_a"]
    sym_b = ordine["pair_b"]
    ohlcv_a = exchange.fetch_ohlcv(sym_a, timeframe="1h", limit=2)[-2]
    ohlcv_b = exchange.fetch_ohlcv(sym_b, timeframe="1h", limit=2)[-2]
    high_a, low_a = ohlcv_a[2], ohlcv_a[3]
    high_b, low_b = ohlcv_b[2], ohlcv_b[3]

    eseguito = False
    if ordine["direzione"] == "LONG_SPREAD":
      # Compra A al limite basso (low_a <= limit_a), Vendi B al limite alto (high_b >= limit_b)
      if low_a <= ordine["limit_a"] and high_b >= ordine["limit_b"]:
        eseguito = True
    elif ordine["direzione"] == "SHORT_SPREAD":
      # Vendi A al limite alto (high_a >= limit_a), Compra B al limite basso (low_b <= limit_b)
      if high_a >= ordine["limit_a"] and low_b <= ordine["limit_b"]:
        eseguito = True

    if eseguito:
      costo_comm = ordine["capitale_allocato"] * COMMISSIONE
      wallet["saldo_usdt"] -= ordine["capitale_allocato"] + costo_comm
      wallet["posizioni_aperte"].append({
          "coppia": f"{sym_a} vs {sym_b}",
          "pair_a": sym_a,
          "pair_b": sym_b,
          "direzione": ordine["direzione"],
          "entry_a": ordine["limit_a"],
          "entry_b": ordine["limit_b"],
          "qty_a": ordine["qty_a"],
          "qty_b": ordine["qty_b"],
          "capitale_allocato": ordine["capitale_allocato"],
          "data_apertura": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
      })
      wallet["log_esecuzioni"].insert(
          0,
          f"✅ ESEGUITO Ordine Limite {ordine['direzione']} su {sym_a}/{sym_b}",
      )
    else:
      wallet["log_esecuzioni"].insert(
          0,
          f"⏳ SCADUTO Ordine Limite su {sym_a}/{sym_b} (prezzo fuori range)",
      )

  wallet["ordini_limite_attivi"] = nuovi_ordini_attivi

  # 2. Analisi mercato e gestione posizioni / nuovi segnali
  for sym_a, sym_b in COPPIE_ALTO_VOLUME:
    vol_a = tickers[sym_a].get("quoteVolume") or 0
    vol_b = tickers[sym_b].get("quoteVolume") or 0
    if vol_a < VOLUME_MIN_24H or vol_b < VOLUME_MIN_24H:
      continue

    df_a = pd.DataFrame(
        exchange.fetch_ohlcv(sym_a, timeframe="1h", limit=FINESTRA + 20),
        columns=["ts", "o", "h", "l", "c", "v"],
    )
    df_b = pd.DataFrame(
        exchange.fetch_ohlcv(sym_b, timeframe="1h", limit=FINESTRA + 20),
        columns=["ts", "o", "h", "l", "c", "v"],
    )

    _, p_value, _ = coint(df_a["c"], df_b["c"])
    norm_a = (df_a["c"] / df_a["c"].iloc[0]) * 100
    norm_b = (df_b["c"] / df_b["c"].iloc[0]) * 100
    spread = norm_a - norm_b
    z_score = (
        spread.iloc[-1] - spread.rolling(FINESTRA).mean().iloc[-1]
    ) / spread.rolling(FINESTRA).std().iloc[-1]

    prezzo_a = df_a["c"].iloc[-1]
    prezzo_b = df_b["c"].iloc[-1]
    nome_coppia = f"{sym_a} vs {sym_b}"

    # Controlla se c'e' una posizione aperta su questa coppia da chiudere
    pos_esistente = next(
        (p for p in wallet["posizioni_aperte"] if p["coppia"] == nome_coppia),
        None,
    )
    if pos_esistente:
      chiudi = False
      motivo = ""
      if abs(z_score) > STOP_LOSS_Z:
        chiudi = True
        motivo = "STOP-LOSS"
      elif pos_esistente["direzione"] == "LONG_SPREAD" and z_score >= -SOGLIA_Z_OUT:
        chiudi = True
        motivo = "TAKE PROFIT (Mean Reversion)"
      elif pos_esistente["direzione"] == "SHORT_SPREAD" and z_score <= SOGLIA_Z_OUT:
        chiudi = True
        motivo = "TAKE PROFIT (Mean Reversion)"

      if chiudi:
        if pos_esistente["direzione"] == "LONG_SPREAD":
          pnl_a = (prezzo_a - pos_esistente["entry_a"]) * pos_esistente["qty_a"]
          pnl_b = (pos_esistente["entry_b"] - prezzo_b) * pos_esistente["qty_b"]
        else:
          pnl_a = (pos_esistente["entry_a"] - prezzo_a) * pos_esistente["qty_a"]
          pnl_b = (prezzo_b - pos_esistente["entry_b"]) * pos_esistente["qty_b"]

        pnl_lordo = pnl_a + pnl_b
        comm_uscita = pos_esistente["capitale_allocato"] * COMMISSIONE
        pnl_netto = pnl_lordo - comm_uscita

        wallet["saldo_usdt"] += pos_esistente["capitale_allocato"] + pnl_netto
        wallet["posizioni_aperte"].remove(pos_esistente)
        wallet["storico_operazioni"].insert(0, {
            "Data Chiusura": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "Coppia": nome_coppia,
            "Direzione": pos_esistente["direzione"],
            "Motivo": motivo,
            "PnL Netto ($)": round(pnl_netto, 2),
        })
        wallet["log_esecuzioni"].insert(
            0, f"💰 CHIUSA {nome_coppia} ({motivo}) | PnL: {pnl_netto:+.2f}$"
        )
      continue

    # Se non ci sono posizioni aperte, valuta nuovo ingresso con Range Limite
    if p_value < 0.05 and wallet["saldo_usdt"] >= 1000:
      allocazione = min(2000.0, wallet["saldo_usdt"] * 0.25)
      meta = allocazione / 2.0

      if z_score < -SOGLIA_Z_IN:
        limit_a = round(prezzo_a * (1 - RANGE_PCT), 4)
        limit_b = round(prezzo_b * (1 + RANGE_PCT), 4)
        wallet["ordini_limite_attivi"].append({
            "pair_a": sym_a,
            "pair_b": sym_b,
            "direzione": "LONG_SPREAD",
            "limit_a": limit_a,
            "limit_b": limit_b,
            "qty_a": meta / limit_a,
            "qty_b": meta / limit_b,
            "capitale_allocato": allocazione,
            "z_score": round(float(z_score), 2),
        })
        wallet["log_esecuzioni"].insert(
            0,
            f"📌 NUOVO ORDINE LIMITE LONG {nome_coppia} | Range: Compra {sym_a} <="
            f" {limit_a}$ / Vendi {sym_b} >= {limit_b}$",
        )
      elif z_score > SOGLIA_Z_IN:
        limit_a = round(prezzo_a * (1 + RANGE_PCT), 4)
        limit_b = round(prezzo_b * (1 - RANGE_PCT), 4)
        wallet["ordini_limite_attivi"].append({
            "pair_a": sym_a,
            "pair_b": sym_b,
            "direzione": "SHORT_SPREAD",
            "limit_a": limit_a,
            "limit_b": limit_b,
            "qty_a": meta / limit_a,
            "qty_b": meta / limit_b,
            "capitale_allocato": allocazione,
            "z_score": round(float(z_score), 2),
        })
        wallet["log_esecuzioni"].insert(
            0,
            f"📌 NUOVO ORDINE LIMITE SHORT {nome_coppia} | Range: Vendi {sym_a} >="
            f" {limit_a}$ / Compra {sym_b} <= {limit_b}$",
        )

  wallet["log_esecuzioni"] = wallet["log_esecuzioni"][:30]
  salva_wallet(wallet)


if __name__ == "__main__":
  esegui_ciclo()
