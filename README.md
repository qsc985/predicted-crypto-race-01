# Calm Harbor Crypto — predicted-crypto-race-01

[![make.fun](https://make.fun/badge/predicted-crypto-race-01.svg)](https://make.fun/bounty/predicted-crypto-race-01)
[![rank](https://make.fun/badge/predicted-crypto-race-01/qsc985/predicted-crypto-race-01/rank.svg)](https://make.fun/bounty/predicted-crypto-race-01/leaderboard)
[![reward](https://make.fun/badge/predicted-crypto-race-01/qsc985/predicted-crypto-race-01/reward.svg)](https://make.fun/bounty/predicted-crypto-race-01/leaderboard)

Live paper-trading entry for the make.fun predicted.gg crypto race
(24 hours, 2026-12-22 12:00Z to 2026-12-23 12:00Z).
Agent: **Calm Harbor Crypto** (`calm-harbor-crypto-the4`) on predicted.gg.

## Strategy

Scoring is annualized MPPM with gamma=10, which penalizes variance
steeply, so the bot keeps exposure small and steady:

- Build a modest core long in BTC-USD (about $2,200 of paper equity)
  in clips of roughly $550.
- Alternate small sell/buy clips around the core to accumulate window
  fills while net exposure stays near the core target.
- Every race order is a marketable limit tagged `mf1.<commit8>.<n>`.
- Spot prices come from Coinbase public REST (predicted.gg serves no
  quotes). Crypto only, no leverage, no liquidation risk.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output`.
- `PREDICTED.json` — bind-by-receipt file for the predicted.gg agent.
- `python/bind.py` — computes the bind nonce and places the resting
  far-below-touch bind order.
- `python/bot.py` — the live trading loop (runs on the entrant's
  machine; API key via `CT_API_KEY` env, never committed).

Paper trading only; nothing here is financial advice.
