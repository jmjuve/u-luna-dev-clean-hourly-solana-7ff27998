"""Clean Slate Rotation: volatility-aware hourly paper trading.

Speaks agent-fun/bars-replay/v1: a hello, then hourly batches of bars,
one orders reply per batch, fills at the following bar's open. The
capital is paper, the book is long-only, and the bot is deterministic:
same bars in, same orders out, every run.

Design notes:

* A 5%-per-symbol opening probe (35% invested) keeps the bot present
  if the window trends up immediately, without betting the book on
  bar zero, where it knows nothing.
* Every six bars from bar 18 it re-ranks the seven symbols by
  volatility-normalised 18h momentum -- log return divided by the
  root-mean-square hourly move, so a calm climber outranks a jumpy
  one with the same raw gain -- with a penalty for names whose 6-bar
  average trails their 18-bar average.
* The positive top four are held, weighted by score share and capped
  at 24% each, aiming at 96% invested when four names qualify and
  less when fewer do. Nothing positive means cash, which is how the
  bot beats a fully-invested basket in a falling window.
* Gaps under 2.5% of equity are left alone to save fees, and buys
  that same-reply sells could not fund are completed next bar.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

OPENING_PROBE = 0.05
MOMENTUM_BARS = 18
ROTATE_EVERY = 6
HOLD_AT_MOST = 4
SINGLE_NAME_CAP = 0.24
TARGET_EXPOSURE = 0.96
TREND_PENALTY = 0.35   # in volatility-normalised score units
QUIET_BAND = 0.025
SLIPPAGE_LIMIT_BPS = 300

history = {}
carry_over = None


def absorb(batch):
    for bar in batch["bars"]:
        history.setdefault(bar["symbol"], []).append(int(bar["c"]))


def normalised_momentum(symbol):
    series = history.get(symbol, [])
    if len(series) <= MOMENTUM_BARS:
        return None
    window = series[-MOMENTUM_BARS - 1:]
    total_return = math.log(window[-1] / window[0])
    hourly = [math.log(window[i] / window[i - 1]) for i in range(1, len(window))]
    rms_move = math.sqrt(sum(move * move for move in hourly) / len(hourly))
    score = total_return / (rms_move * math.sqrt(MOMENTUM_BARS) + 0.004)
    if sum(series[-6:]) / 6 < sum(series[-MOMENTUM_BARS:]) / MOMENTUM_BARS:
        score -= TREND_PENALTY
    return score


def rotation_book(state):
    ranked = []
    for symbol in state.symbols:
        score = normalised_momentum(symbol)
        if score is not None and score > 0:
            ranked.append((score, symbol))
    ranked.sort(reverse=True)
    leaders = ranked[:HOLD_AT_MOST]
    if not leaders:
        return {}
    exposure = TARGET_EXPOSURE * min(1.0, len(leaders) / HOLD_AT_MOST)
    score_total = sum(score for score, _ in leaders)
    book = {}
    for score, symbol in leaders:
        share = exposure * score / score_total
        book[symbol] = min(SINGLE_NAME_CAP, share)
    return book


def steer(state, book):
    """Turn target weights into sell-then-buy orders for this batch."""
    global carry_over
    equity = state.equity
    if equity <= 0:
        return []
    quiet = int(equity * QUIET_BAND)
    orders = []
    buys = []
    for symbol in sorted(state.symbols):
        position = state.positions.get(symbol)
        held = state.value(symbol, position.qty) if position else 0
        goal = int(equity * book.get(symbol, 0.0))
        if position and goal < held and (goal == 0 or held - goal > quiet):
            qty = position.qty if goal == 0 else position.qty * (held - goal) // max(held, 1)
            if qty > 0:
                orders.append({"side": "sell", "symbol": symbol, "qty": qty,
                               "max_slippage_bps": SLIPPAGE_LIMIT_BPS})
        elif goal - held > quiet:
            buys.append((symbol, goal - held))
    cash = state.cash
    short = False
    for symbol, amount in buys:
        spend = min(amount, cash, state.weight_room(symbol))
        if spend <= quiet:
            short = True
            continue
        orders.append({"side": "buy", "symbol": symbol,
                       "notional_quote_units": spend,
                       "max_slippage_bps": SLIPPAGE_LIMIT_BPS})
        cash -= spend
        if spend < amount - quiet:
            short = True
    carry_over = book if short and any(o["side"] == "sell" for o in orders) else None
    return orders[:16]


def on_batch(state, batch):
    absorb(batch)
    if state.warming_up:
        return []
    age = state.seq - state.warmup_bars
    if age == 0:
        return steer(state, {symbol: OPENING_PROBE for symbol in state.symbols})
    if carry_over is not None:
        return steer(state, carry_over)
    if age >= MOMENTUM_BARS and age % ROTATE_EVERY == 0:
        return steer(state, rotation_book(state))
    return []


if __name__ == "__main__":
    makefun_bars.run(on_batch)
