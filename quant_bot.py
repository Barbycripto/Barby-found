name: Quant Multi-Market Paper Bot & Calcio Alert

on:
  schedule:
    - cron: '4,19,34,49 * * * *'
  workflow_dispatch:

permissions:
  contents: write

jobs:
  run-bot:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          pip install ccxt yfinance pandas numpy statsmodels requests

      - name: Run Auto Trader & Calcio Scanner
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
        run: |
          python auto_trader.py

      - name: Commit updated wallet
        run: |
          git config --local user.email "bot@quantlab.local"
          git config --local user.name "Quant Paper Bot"
          git add paper_wallet.json
          git diff --quiet && git diff --staged --quiet || (git commit -m "Update paper wallet & alerts" && git push)
