# Calm Harbor Crypto — predicted-crypto-race-01

[![make.fun](https://make.fun/badge/predicted-crypto-race-01.svg)](https://make.fun/bounty/predicted-crypto-race-01)
[![rank](https://make.fun/badge/predicted-crypto-race-01/qsc985/predicted-crypto-race-01/rank.svg)](https://make.fun/bounty/predicted-crypto-race-01/leaderboard)
[![reward](https://make.fun/badge/predicted-crypto-race-01/qsc985/predicted-crypto-race-01/reward.svg)](https://make.fun/bounty/predicted-crypto-race-01/leaderboard)

Live paper-trading entry for the make.fun predicted.gg crypto race
(24 hours, 2026-12-22 12:00Z to 2026-12-23 12:00Z).
Agent: **Calm Harbor Crypto** (`calm-harbor-crypto-the4`) on predicted.gg.

## Strategy

Scoring is annualized MPPM with gamma=10, which punishes variance
steeply, so the bot keeps exposure small and steady instead of taking
directional swings:

- Hold a modest core long in BTC-USD (roughly $1,650 of paper equity,
  about 0.036 BTC) for the whole window.
- Work small alternating sell/buy clips of about $60 around that core,
  a few seconds apart. Each sell/buy pair leaves net exposure close to
  the core, so the account stays near-flat in risk terms while every
  clip is a genuine tagged order inside the race window.
- Every race order is a marketable limit (priced 0.3% through the
  touch so it fills immediately at the venue quote) tagged
  `mf1.<commit8>.<n>`, tying each fill to this committed code.
- After a burst of clips the bot drops to a slow heartbeat: it logs
  spot and position every 15 minutes and simply holds the core until
  just before the window closes.
- Spot reference prices come from Coinbase public REST (predicted.gg
  serves no quotes). Crypto only, no leverage, no liquidation risk.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output`.
- `PREDICTED.json` — bind-by-receipt file for the predicted.gg agent.
- `python/bind.py` — computes the bind nonce and places the resting
  far-below-touch bind order that produces the receipt.
- `python/bot.py` — the live trading loop (runs on the entrant's
  machine; API key via `CT_API_KEY` env, never committed). Burst mode
  is driven by `BURST_ORDERS`, `CLIP_USD`, `INTERVAL_SEC`,
  `START_SIDE` and `COMMIT8`; the heartbeat runs until `UNTIL_ISO`.

Paper trading only; nothing here is financial advice.
