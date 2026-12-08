# pump-paper-bot

[![make.fun](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/stji13042004-collab/pump-paper-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/stji13042004-collab/pump-paper-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)

Entry for the make.fun bounty "Pump.fun 6H Paper Bot Sprint: Free Entry, Top 3 Win"
(`agent-fun/replay/v2`, 10 SOL paper capital, ranked by net PnL).

Selective momentum continuation: the bot buys only curves a few minutes old
that hold at least 5 SOL of real reserve and show broad buy pressure over the
last ~2 minutes (net inflow at least 2.5 SOL, several distinct buyers, price
up 15-60% and near its window high, no single wallet dominating). It starts
small, adds only into strength up to 0.20 SOL per coin, and exits whole on a
6% stop loss, a trailing stop, a 45% take profit, a creator sell, staleness,
or a ~6 minute time limit. Small pacing probes keep the distinct-coin round
trips on schedule for the 20-coin guardrail.

`main.py` is Python standard library only and deterministic; `vendor/`
holds the make.fun Python bot shim from the competition kit. `backtest.py`
is an approximate local replay of the kit dev dataset and is not run by the
grader.
