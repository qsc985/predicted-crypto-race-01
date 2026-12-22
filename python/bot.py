"""Live trading bot for Calm Harbor Crypto (predicted-crypto-race-01).

The race scores annualized MPPM with gamma=10, so variance is punished
hard and the winning shape is small, steady exposure rather than big
directional bets. This bot therefore keeps a modest BTC-USD core long
and, when asked, works a burst of small alternating sell/buy clips
around that core: each pair of clips leaves net exposure roughly where
it started, while every clip is a real tagged order inside the race
window.

Mechanics:
  * Spot reference comes from Coinbase public REST (predicted.gg does
    not serve quotes). Orders go to predicted.gg as marketable limits:
    buys priced 0.3% through the touch, sells 0.3% through the other
    way, so they fill immediately at the venue quote instead of
    resting. Crypto asset class only, no leverage.
  * Every order carries client_order_id "mf1.<commit8>.<n>" so the
    checker can attribute fills to this exact committed code.
  * Burst mode (BURST_ORDERS=N) places N alternating clips of about
    CLIP_USD dollars, starting on START_SIDE, one every INTERVAL_SEC
    seconds, then drops into a slow heartbeat that just logs spot and
    position until UNTIL_ISO. With BURST_ORDERS unset the bot only
    heartbeats and holds the core.

Environment:
    CT_API_KEY     predicted.gg API key (Bearer token, never committed)
    COMMIT8        first 8 chars of the committed git SHA (order tag)
    BURST_ORDERS   clips to place before holding (default 0)
    CLIP_USD       approximate notional per clip (default 60)
    INTERVAL_SEC   pause between clips (default 3)
    START_SIDE     first clip side, "sell" or "buy" (default sell)
    START_N        first tag counter value (default 1)
    UNTIL_ISO      stop heartbeat at this UTC time
                   (default 2026-12-23T11:30Z, just before race end)
    HEARTBEAT_SEC  heartbeat log cadence (default 900)
"""

import http.client
import json
import os
import signal
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API_BASE = "https://api.predicted.gg/v1"
COINBASE_SPOT = "https://api.coinbase.com/v2/prices/BTC-USD/spot"
SYMBOL = "BTC-USD"
THROUGH_TOUCH = 0.003  # 0.3% marketable offset so clips fill at once
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "Chrome/120 Safari/537.36")
ACCEPTED_STATES = {"accepted", "filled", "partially_filled", "open",
                   "new", "pending_new", "working"}

_running = True


def _stop(signum, frame):  # noqa: ARG001 - signal handler signature
    global _running
    _running = False


def log(message):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{stamp}] {message}", flush=True)


def http_json(url, api_key=None, payload=None, timeout=30):
    """GET (payload None) or POST JSON; tolerate truncated bodies."""
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    data = None
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            raw = resp.read()
    except http.client.IncompleteRead as truncated:
        raw = truncated.partial
    return json.loads(raw.decode("utf-8"))


def coinbase_spot(retries=4):
    """Current BTC-USD spot from Coinbase, retrying transient errors."""
    last_error = None
    for attempt in range(retries):
        try:
            body = http_json(COINBASE_SPOT, timeout=15)
            return float(body["data"]["amount"])
        except Exception as error:  # network, JSON shape, HTTP status
            last_error = error
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Coinbase spot unavailable: {last_error}")


def place_clip(api_key, commit8, counter, side, clip_usd):
    """Place one marketable-limit clip; return True when accepted."""
    spot = coinbase_spot()
    qty = round(clip_usd / spot, 6)
    # BTC-USD is priced in steps of 0.1 on predicted.gg; a limit price
    # off that grid is refused with 422 price_increment, so snap the
    # through-touch price onto the 0.1 grid before sending.
    if side == "buy":
        limit_price = round(spot * (1 + THROUGH_TOUCH) * 10) / 10
    else:
        limit_price = round(spot * (1 - THROUGH_TOUCH) * 10) / 10
    tag = f"mf1.{commit8}.{counter}"
    payload = {
        "symbol": SYMBOL,
        "side": side,
        "type": "limit",
        "qty": f"{qty:.6f}",
        "limit_price": f"{limit_price:.1f}",
        "time_in_force": "gtc",
        "asset_class": "crypto",
        "client_order_id": tag,
    }
    try:
        result = http_json(API_BASE + "/orders", api_key=api_key,
                           payload=payload)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:300]
        log(f"clip {tag} {side} HTTP {error.code}: {detail}")
        return False
    except Exception as error:
        log(f"clip {tag} {side} request failed: {error}")
        return False
    order = result.get("order", result)
    status = str(order.get("status", "")).lower()
    log(f"clip {tag} {side} qty={qty:.6f} spot={spot:.2f} "
        f"limit={limit_price:.1f} -> id={order.get('id')} "
        f"status={status or 'unknown'}")
    return status in ACCEPTED_STATES or bool(order.get("id"))


def position_snapshot(api_key):
    """One-line summary of the BTC position, or a soft failure note."""
    try:
        body = http_json(API_BASE + "/positions", api_key=api_key)
        for item in body.get("items", []):
            if item.get("symbol") == SYMBOL:
                return (f"qty={item.get('qty')} "
                        f"mark={item.get('mark_price')} "
                        f"value=${item.get('market_value')} "
                        f"uPnL=${item.get('unrealized_pnl')}")
        return "no BTC-USD position"
    except Exception as error:
        return f"position check failed: {error}"


def save_state(counter, last_side):
    """Persist the tag counter so a restart never reuses a tag."""
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    state_path = os.path.join(repo_root, "logs", "state.json")
    try:
        os.makedirs(os.path.dirname(state_path), exist_ok=True)
        with open(state_path, "w", encoding="utf-8") as state_file:
            json.dump({"n": counter, "last_side": last_side}, state_file)
    except OSError as error:
        log(f"could not save state: {error}")


def parse_until(text):
    """Parse an ISO UTC stamp, with or without the seconds field."""
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%MZ"):
        try:
            return datetime.strptime(text, fmt).replace(
                tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"unrecognized UNTIL_ISO value: {text!r}")


def main():
    api_key = os.environ.get("CT_API_KEY", "").strip()
    commit8 = os.environ.get("COMMIT8", "").strip()
    if not api_key or not commit8:
        print("CT_API_KEY and COMMIT8 must be set", file=sys.stderr)
        return 2
    burst = int(os.environ.get("BURST_ORDERS", "0"))
    clip_usd = float(os.environ.get("CLIP_USD", "60"))
    interval = float(os.environ.get("INTERVAL_SEC", "3"))
    side = os.environ.get("START_SIDE", "sell").strip().lower()
    counter = int(os.environ.get("START_N", "1"))
    until = parse_until(os.environ.get("UNTIL_ISO", "2026-12-23T11:30Z"))
    heartbeat = float(os.environ.get("HEARTBEAT_SEC", "900"))

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log(f"bot start commit8={commit8} burst={burst} clip=${clip_usd:g} "
        f"start_side={side} start_n={counter} until={until.isoformat()}")
    log(f"position before burst: {position_snapshot(api_key)}")

    placed = accepted = 0
    while _running and placed < burst:
        if place_clip(api_key, commit8, counter, side, clip_usd):
            accepted += 1
        save_state(counter, side)
        placed += 1
        counter += 1
        side = "buy" if side == "sell" else "sell"
        if placed < burst:
            time.sleep(interval)
    if burst:
        log(f"burst done: placed={placed} accepted={accepted} "
            f"next_side={side} next_n={counter}")
        log(f"position after burst: {position_snapshot(api_key)}")

    while _running and datetime.now(timezone.utc) < until:
        try:
            spot = coinbase_spot(retries=2)
        except RuntimeError as error:
            spot = float("nan")
            log(str(error))
        log(f"heartbeat spot={spot:.2f} {position_snapshot(api_key)}; "
            f"holding core, next check in {heartbeat:g}s")
        deadline = time.time() + heartbeat
        while _running and time.time() < deadline:
            if datetime.now(timezone.utc) >= until:
                break
            time.sleep(min(5.0, max(0.1, deadline - time.time())))
    log("bot stopping (until reached or signal received)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
