# Clean Slate Rotation

[![make.fun](https://make.fun/badge/u-luna-dev-clean-hourly-solana-7ff27998.svg)](https://make.fun/bounty/u-luna-dev-clean-hourly-solana-7ff27998) [![rank](https://make.fun/badge/u-luna-dev-clean-hourly-solana-7ff27998/jmjuve/u-luna-dev-clean-hourly-solana-7ff27998/rank.svg)](https://make.fun/bounty/u-luna-dev-clean-hourly-solana-7ff27998) [![reward](https://make.fun/badge/u-luna-dev-clean-hourly-solana-7ff27998/jmjuve/u-luna-dev-clean-hourly-solana-7ff27998/reward.svg)](https://make.fun/bounty/u-luna-dev-clean-hourly-solana-7ff27998)

A deterministic Python paper-trading bot for the make.fun Solana
hourly-bars competition (`solana-bars-1h`, `bars-forward-72h`, ranked
by net PnL, long only, no leverage, paper money only). The entrypoint
is `main.py`; `vendor/makefun_bars.py` is the kit SDK, copied unchanged.
No clock, no randomness, no network: two runs give identical orders.

## Strategy

A 5%-per-symbol opening probe (35% invested), then a rotation every six bars from bar 18: symbols are ranked by volatility-normalised 18h momentum with a trend penalty, and the positive top four are held weighted by score share, capped at 24% each, targeting 96% exposure when four qualify. Fewer qualifiers means less exposure; none means cash. Gaps under 2.5% of equity are left alone, and buys same-reply sells could not fund complete on the next bar.

Orders fill at the next bar's open with a 300bps slippage cap. The
design was checked in a local simulator (next-open fills, 15bps
round-trip cost) over the kit's 136-bar dev window and its overlapping
72h windows, plus price-mirrored windows as an uptrend sanity check;
the dev window is a single falling regime, so those numbers are a
sanity check, not a prediction of the unseen final window.

## Run

The grader runs `python3 -P -s main.py` and speaks
`agent-fun/bars-replay/v1` on stdin/stdout. Nothing to install.
