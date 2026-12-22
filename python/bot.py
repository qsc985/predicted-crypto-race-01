#!/usr/bin/env python3
"""Calm Harbor Crypto: low-variance live bot for predicted-crypto-race-01.

MPPM(gamma=10) punishes variance hard, so sizing stays deliberately
small relative to paper equity:

  - Build a modest core long in BTC-USD (about $2,200) in clips of
    roughly $550 each, priced as marketable limits off Coinbase spot
    (predicted.gg itself serves no quotes).
  - Once the core is in place, alternate small sell/buy clips around
    it so window fills accumulate while net exposure stays near core.
  - Every race order carries client_order_id mf1.<commit8>.<n> with a
    monotonically increasing counter persisted in logs/state.json.
  - Fast cadence only until the fill target is reached, then a slow
    heartbeat cadence until shortly before the deadline; the core is
    held, never levered, and no other asset class is touched.

Env: CT_API_KEY, COMMIT8. Optional: CORE_USD, CLIP_USD, TARGET_FILLS,
FAST_INTERVAL_SEC, SLOW_INTERVAL_SEC, UNTIL_ISO, STATE_FILE,
PREDICTED_API_URL.
"""

import json
import os
import subprocess
import time
from datetime import datetime, timezone

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36"
API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
SYMBOL = "BTC-USD"
ASSET_CLASS = "crypto"
CORE_USD = float(os.environ.get("CORE_USD", "2200"))
CLIP_USD = float(os.environ.get("CLIP_USD", "550"))
TARGET_FILLS = int(os.environ.get("TARGET_FILLS", "16"))
FAST_INTERVAL_SEC = int(os.environ.get("FAST_INTERVAL_SEC", "25"))
SLOW_INTERVAL_SEC = int(os.environ.get("SLOW_INTERVAL_SEC", "900"))
UNTIL = os.environ.get("UNTIL_ISO", "2026-12-23T11:30:00Z")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_FILE = os.environ.get(
    "STATE_FILE", os.path.join(REPO_ROOT, "logs", "state.json")
)


def log(message):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{stamp}] {message}", flush=True)


def curl_json(url, api_key=None, payload=None):
    cmd = ["curl", "-s", "-A", UA]
    if api_key:
        cmd += ["-H", "Authorization: Bearer " + api_key]
    if payload is not None:
        cmd += ["-X", "POST", "-H", "Content-Type: application/json",
                "-d", json.dumps(payload)]
    cmd.append(url)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        log(f"non-json response from {url}: {proc.stdout[:200]}")
        return {}


def spot_price():
    data = curl_json("https://api.coinbase.com/v2/prices/BTC-USD/spot")
    return float(data["data"]["amount"])


def load_state():
    if os.path.isfile(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    return {"n": 0, "last_side": "sell"}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as fh:
        json.dump(state, fh)


def window_fills(api_key):
    data = curl_json(API + "/v1/fills", api_key)
    fills = data.get("fills") or data.get("items") or data.get("data") or []
    return len([f for f in fills if f.get("asset_class") == ASSET_CLASS])


def position_qty(api_key):
    data = curl_json(API + "/v1/positions", api_key)
    positions = data.get("positions") or data.get("items") or data.get("data") or []
    for pos in positions:
        if pos.get("symbol") == SYMBOL:
            return float(pos.get("qty") or pos.get("quantity") or 0)
    return 0.0


def place_clip(api_key, commit8, state, side, price):
    state["n"] += 1
    qty = CLIP_USD / price
    # BTC-USD tick on predicted.gg is 0.1; cross the touch slightly so
    # the limit is marketable, then round onto the tick.
    limit = round(price * (1.003 if side == "buy" else 0.997), 1)
    payload = {
        "client_order_id": f"mf1.{commit8}.{state['n']}",
        "symbol": SYMBOL,
        "asset_class": ASSET_CLASS,
        "side": side,
        "type": "limit",
        "qty": f"{qty:.6f}",
        "limit_price": f"{limit:.2f}",
        "time_in_force": "gtc",
    }
    resp = curl_json(API + "/v1/orders", api_key, payload)
    order = resp.get("order") or {}
    log(
        f"{side} clip n={state['n']} qty={qty:.6f} limit={limit:.2f} -> "
        f"id={order.get('id') or order.get('order_id')} "
        f"status={order.get('status')} raw={json.dumps(resp)[:220]}"
    )
    state["last_side"] = side
    save_state(state)
    return order


def main():
    api_key = os.environ["CT_API_KEY"]
    commit8 = os.environ["COMMIT8"]
    until = datetime.fromisoformat(UNTIL.replace("Z", "+00:00"))
    state = load_state()
    log(
        f"calm harbor start core=${CORE_USD:.0f} clip=${CLIP_USD:.0f} "
        f"target_fills={TARGET_FILLS} until={UNTIL} commit8={commit8}"
    )
    while datetime.now(timezone.utc) < until:
        fills = 0
        try:
            price = spot_price()
            qty = position_qty(api_key)
            notional = qty * price
            fills = window_fills(api_key)
            log(f"spot={price:.2f} qty={qty:.6f} notional=${notional:.0f} fills={fills}")
            if fills >= TARGET_FILLS and notional >= CORE_USD * 0.7:
                log("fill target reached; holding core on slow cadence")
            elif notional < CORE_USD * 0.9:
                place_clip(api_key, commit8, state, "buy", price)
            else:
                side = "sell" if state["last_side"] == "buy" else "buy"
                place_clip(api_key, commit8, state, side, price)
            save_state(state)
        except Exception as exc:  # survive feed/API hiccups, keep racing
            log(f"loop error: {exc}")
        time.sleep(FAST_INTERVAL_SEC if fills < TARGET_FILLS else SLOW_INTERVAL_SEC)
    log("deadline guard reached; exiting with core held")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
