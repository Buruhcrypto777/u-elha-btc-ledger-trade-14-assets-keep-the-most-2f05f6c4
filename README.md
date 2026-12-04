# BTC Ledger: Trade 14 Assets, Keep the Most BTC

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Buruhcrypto777/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Buruhcrypto777/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A drawdown-aware trend bot for the [BTC Ledger bounty](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) ($50 pot, escrowed on Solana). It starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles, scored on final BTC × (1 − worst drawdown).

## How it decides

- **Entry:** fast EMA (6 candles) above slow EMA (24 candles) by at least 1.00% for 2 consecutive closes, with 6-candle momentum of at least 0.30%; buys 30% of total holdings per asset, at most one position per asset.
- **Exit:** sells the whole position when the fast EMA crosses back below the slow EMA, when the close falls 3.5% under the position's peak, or from step 284 of 288.
- **Safety:** if it has still not traded by step 200, the trend bar relaxes to 0.50% so a quiet window does not leave it with zero filled trades. No new positions after step 264.
- **Exactness:** pure Python 3.13 standard library, integer-only arithmetic on prices and money, fully deterministic — two runs give byte-identical decisions. See [STRATEGY.md](STRATEGY.md) for the full write-up.

Practice window (2026-12-01–2026-12-04, 288 steps, local replay of the RULES.txt ledger): score **1.0226 BTC**, final **1.0412 BTC**, worst drawdown **1.79%**, 8 filled trades, 0 rejected orders — versus the kit momentum baseline at 0.6209 BTC.

## Run it

```sh
# Feed it candle lines on stdin, one JSON object per line; it answers
# each with one decision line on stdout, then exits on EOF.
python3 main.py < candles.ndjson
```

No dependencies, no network, no configuration. A candle line looks like:

```json
{"asset":"ETH","t":1796084100000,"open":"27964165197","high":"27964165197","low":"27817000000","close":"27900000000","volume":"0"}
```

and each answer is one of `{"action":"hold"}`, `{"action":"buy","pct":30}` or `{"action":"sell","pct":100}`.

---

Built for the make.fun bounty — [enter or follow it here](https://make.fun/r/1dmvtzwc).
