#!/usr/bin/env python3
"""BTC Ledger trend bot (btc-ledger/v1): drawdown-aware EMA trend following.

Reads one 15-minute candle line per asset (ETH, SOL, RAY, quoted in BTC)
on stdin and answers each with exactly one decision line on stdout:
{"action":"hold"} or {"action":"buy","pct":N} or {"action":"sell","pct":N}.

Idea: score = final BTC x (1 - worst drawdown), so a gain bought with a
deep drawdown is worth little. The bot therefore only buys a confirmed
uptrend, sizes each trade at 30% of total holdings (never all-in on one
noisy candle), and cuts a position on trend reversal or on a 3.5%
trailing stop from its own peak close. In a down or choppy market it
stays in BTC. The trend bar is deliberately strict -- the fast EMA must
clear the slow EMA by a full 1.00% -- because each round trip costs
0.6% in fees and a fill lags one candle behind the signal; weak
crossovers are mostly noise. If the bot has still not traded by step
200 it relaxes that bar to 0.50%, so a quiet window does not leave it
sitting out entirely (an entry with no filled trade takes no prize).

All arithmetic on prices and money is exact Python integers (pBTC);
no floats touch money. Fully deterministic: no randomness, no clock,
no dict-order dependence (assets are handled in fixed order).

Protocol recap (RULES.txt): prices are decimal integer strings in pBTC
per whole unit; an order fills at the asset's NEXT candle open with a
0.3% fee; a buy's pct is of total holdings E (BTC balance + positions
at latest close); a sell of more than the position sells it all.
"""

import json
import sys

STEP_MS = 15 * 60_000
TOTAL_STEPS = 288          # both practice and final windows are 288 steps
FAST_N = 6                 # fast EMA span, in candles (90 minutes)
SLOW_N = 24                # slow EMA span, in candles (6 hours)
CONFIRM = 2                # consecutive closes with fast above slow to buy
MARGIN_BPS = 100           # fast must clear slow by 1.00% to count as trend
RELAXED_MARGIN_BPS = 50    # margin used after step 200 if never traded yet
RELAX_AFTER = 200          # step from which the relaxed margin applies
MOM_BPS = 30               # close must beat its close 6 candles ago by 0.30%
MOM_LAG = 6
BUY_PCT = 30               # percent of total holdings per entry
TRAIL_BPS = 350            # sell when close falls 3.5% under the position peak
NO_BUY_AFTER = 264         # stop opening new positions in the last 24 steps
FORCE_EXIT_AT = 284        # from here, exit any remaining position
PBTC = 10 ** 12
FEE_NUM = 9970             # after-fee factor, per 10_000


def after_fee(x):
    return x * FEE_NUM // 10_000


class AssetState:
    """Per-asset trend state, position state and the bot's own ledger."""

    __slots__ = ("fast", "slow", "closes", "confirm", "qty", "pending",
                 "peak", "entry_step")

    def __init__(self):
        self.fast = None      # fast EMA of the close, int pBTC
        self.slow = None      # slow EMA of the close, int pBTC
        self.closes = []      # recent closes, oldest first (max MOM_LAG+1)
        self.confirm = 0      # consecutive closes with fast above slow
        self.qty = 0          # units held, in 10^-12 units
        self.pending = None   # (side, amount, t): amount is spend (buy) or qty (sell)
        self.peak = 0         # highest close since the position opened
        self.entry_step = -1


def ema_update(ema, price, n):
    """One EMA step with integer arithmetic: ema += (price - ema) // n."""
    if ema is None:
        return price
    return ema + (price - ema) // n


def decide(line, states, btc, latest, step, meta):
    """One candle line -> one decision dict. `btc` is [balance]; `latest`
    maps asset -> latest close; `step` is the 0-based step index; `meta`
    carries run-wide flags (here: whether any buy has filled yet)."""
    try:
        c = json.loads(line)
    except ValueError:
        return {"action": "hold"}
    if not isinstance(c, dict):
        return {"action": "hold"}
    asset = c.get("asset")
    t = c.get("t")
    open_s = c.get("open")
    close_s = c.get("close")
    if (not isinstance(asset, str) or type(t) is not int
            or not isinstance(open_s, str) or not open_s.isascii()
            or not open_s.isdigit() or not isinstance(close_s, str)
            or not close_s.isascii() or not close_s.isdigit()
            or len(open_s) > 20 or len(close_s) > 20):
        return {"action": "hold"}
    st = states.setdefault(asset, AssetState())
    o = int(open_s)
    k = int(close_s)

    # Settle this asset's pending order: it filled at this candle's open
    # when this line is exactly one step after the decision (the replay
    # fills every order of a step before the next step's first line).
    if st.pending is not None and t == st.pending[2] + STEP_MS:
        side, amount, _pt = st.pending
        if side == "buy":
            q = after_fee(amount) * PBTC // o
            if q > 0:
                btc[0] -= amount
                st.qty += q
                meta["traded"] = True
        else:
            btc[0] += after_fee(amount * o // PBTC)
            st.qty -= amount
    st.pending = None
    latest[asset] = k

    # Trend state from this candle's close. The margin bar relaxes late
    # in the window when the bot has never traded, so a quiet window
    # still produces at least one filled trade.
    margin = MARGIN_BPS
    if step >= RELAX_AFTER and not meta["traded"]:
        margin = RELAXED_MARGIN_BPS
    st.fast = ema_update(st.fast, k, FAST_N)
    st.slow = ema_update(st.slow, k, SLOW_N)
    st.closes.append(k)
    if len(st.closes) > MOM_LAG + 1:
        st.closes.pop(0)
    if st.fast * 10_000 > st.slow * (10_000 + margin):
        st.confirm += 1
    else:
        st.confirm = 0
    if st.qty > 0 and k > st.peak:
        st.peak = k

    # Total holdings E: BTC balance plus positions at latest closes.
    # Pending buys still count as BTC here, exactly as the replay does.
    equity = btc[0]
    for a, s in states.items():
        if s.qty > 0:
            equity += s.qty * latest[a] // PBTC

    held = st.qty > 0
    if held:
        # Exit: trend reversed, trailing stop hit, or the window is ending.
        trend_down = st.fast < st.slow
        stop_hit = k * 10_000 < st.peak * (10_000 - TRAIL_BPS)
        late = step >= FORCE_EXIT_AT
        if trend_down or stop_hit or late:
            st.pending = ("sell", st.qty, t)
            return {"action": "sell", "pct": 100}
        return {"action": "hold"}

    # Entry: confirmed uptrend with momentum, early enough in the window.
    if step >= NO_BUY_AFTER:
        return {"action": "hold"}
    if st.confirm < CONFIRM:
        return {"action": "hold"}
    if len(st.closes) < MOM_LAG + 1:
        return {"action": "hold"}
    if st.closes[-1] * 10_000 <= st.closes[0] * (10_000 + MOM_BPS):
        return {"action": "hold"}
    spend = equity * BUY_PCT // 100
    waiting_buys = sum(s.pending[1] for s in states.values()
                       if s.pending is not None and s.pending[0] == "buy")
    if spend > btc[0] - waiting_buys or spend <= 0:
        return {"action": "hold"}
    st.pending = ("buy", spend, t)
    st.peak = k
    st.entry_step = step
    return {"action": "buy", "pct": BUY_PCT}


def main():
    """Answer every line on stdin with one decision line on stdout,
    flushed at once, until end of input, then exit."""
    states = {}
    latest = {}
    meta = {"traded": False}
    btc = [PBTC]            # start: 1 BTC = 1,000,000,000,000 pBTC
    seen_t = set()
    step = -1
    out = sys.stdout
    src = sys.stdin.buffer
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        try:
            t = json.loads(line).get("t")
        except ValueError:
            t = None
        if isinstance(t, int) and t not in seen_t:
            seen_t.add(t)
            step += 1
        out.write(json.dumps(decide(line, states, btc, latest, step, meta),
                             separators=(",", ":")) + "\n")
        out.flush()


main()
