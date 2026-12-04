# STRATEGY.md — BTC Ledger trend bot

## Goal

Score = final BTC × (1 − worst drawdown). A gain bought with a deep
drawdown is worth little, so this bot treats capital preservation as
equal to gains: it only buys a confirmed uptrend, never goes all-in on
one noisy candle, and cuts losers fast.

## What the bot sees

One line per 15-minute candle per asset (ETH, SOL, RAY, each quoted in
BTC as integer pBTC strings), in the order ETH, SOL, RAY. It never sees
its balance, its fills, or any greeting — so it keeps its own ledger:
BTC balance, quantities held, and pending orders, settled exactly as
the replay settles them (an order fills at the asset's next candle
open, with a 0.3% fee). That ledger gives it total holdings E, which
is what every buy/sell percent is taken of.

## Entry (buy 30% of total holdings)

All of these must hold on an asset's candle:

1. **Trend:** fast EMA (6 candles, 90 min) above slow EMA (24 candles,
   6 h) by at least **1.00%**, for **2 consecutive closes**.
2. **Momentum:** the close beats the close 6 candles ago by at least
   **0.30%**.
3. **Timing:** before step 264 of 288, so a new position has time to
   work and is not opened into the forced closing sale.
4. **Funds:** the 30% spend fits the BTC balance after pending buys.

The bar is deliberately strict: each round trip costs 0.6% in fees
and every fill lags one candle behind the signal, so weak crossovers
are mostly noise. At most one position per asset; up to three assets
can be held at once.

**Late-window relaxation:** if the bot has still not traded by step
200, the trend bar relaxes to 0.50%. An entry with no filled trade
ranks below every entry that traded and takes no prize, so a quiet
window must not leave the bot sitting out entirely.

## Exit (sell 100% of the position)

Whichever comes first:

- **Trend reversal:** fast EMA falls below slow EMA.
- **Trailing stop:** the close falls **3.5%** below the highest close
  since the position opened.
- **Window end:** from step 284 the bot exits any remaining position
  (fills at step 285's open), rather than riding the last candles into
  the forced closing sale.

## What it does not do

- No leverage, no shorting, no all-in trades (max 30% of holdings per
  entry, one position per asset).
- No randomness, no wall clock, no floats for money: all prices and
  amounts are exact Python integers, so two runs give byte-identical
  decisions.
- No trading in the first candles: the EMAs need history before any
  signal can confirm.

## Practice-window result

Backtested on the kit's practice window (2026-12-01–2026-12-04,
288 steps) with a local replay implementing the RULES.txt ledger
exactly: **score 1,022,561,563,361 pBTC (1.0226 BTC), final
1.0412 BTC, worst drawdown 1.79%, 8 filled trades, 0 rejected
orders** — versus the kit's momentum baseline at 0.6209 BTC. The
practice window is not the final window (recorded after entries
close), so the parameters were chosen in a flat region of the sweep
(margins 0.50%–1.50% all score ≈1.02), not at a sharp optimum.
