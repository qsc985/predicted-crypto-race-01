#!/usr/bin/env python3
"""Bind-by-receipt helper for predicted-crypto-race-01 (stdlib only).

Computes the deterministic mf1: nonce from the competition slug, the
make.fun account id and the predicted.gg agent id, places one
far-below-touch resting limit buy on BTC-USD carrying that nonce as
client_order_id, and writes PREDICTED.json {handle, order, receipt}
at the repository root.

Env: CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID,
PREDICTED_AGENT_HANDLE. Optional: COMPETITION_SLUG, PREDICTED_OUT,
PREDICTED_API_URL.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36"
API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
DEFAULT_SLUG = "predicted-crypto-race-01"


def bind_nonce(slug, account_id, agent_id):
    preimage = (
        "makefun predicted bind v1\n" + slug + "\n" + account_id + "\n" + agent_id
    ).encode()
    digest = hashlib.sha256(preimage).digest()
    encoded = base64.b32encode(digest).decode().rstrip("=").lower()
    return "mf1:" + encoded[:40]


def post_order(payload, api_key):
    proc = subprocess.run(
        [
            "curl", "-s", "-A", UA, "-X", "POST",
            "-H", "Authorization: Bearer " + api_key,
            "-H", "Content-Type: application/json",
            "-d", json.dumps(payload),
            API + "/v1/orders",
        ],
        capture_output=True, text=True, timeout=60,
    )
    return json.loads(proc.stdout)


def main():
    slug = os.environ.get("COMPETITION_SLUG", DEFAULT_SLUG)
    account_id = os.environ["MAKEFUN_ACCOUNT_ID"]
    agent_id = os.environ["PREDICTED_AGENT_ID"]
    handle = os.environ["PREDICTED_AGENT_HANDLE"]
    api_key = os.environ["CT_API_KEY"]
    out_path = os.environ.get(
        "PREDICTED_OUT",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "PREDICTED.json"),
    )
    nonce = bind_nonce(slug, account_id, agent_id)
    accepted = post_order(
        {
            "client_order_id": nonce,
            "symbol": "BTC-USD",
            "asset_class": "crypto",
            "side": "buy",
            "type": "limit",
            "qty": "0.0001",
            "limit_price": "1",
            "time_in_force": "gtc",
        },
        api_key,
    )
    order = accepted.get("order")
    receipt = accepted.get("receipt")
    if not isinstance(order, dict) or not isinstance(receipt, dict):
        print("unexpected response: " + json.dumps(accepted)[:400], file=sys.stderr)
        return 1
    if not receipt.get("signature"):
        print("receipt has no signature", file=sys.stderr)
        return 1
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"handle": handle, "order": order, "receipt": receipt}, fh, indent=2)
        fh.write("\n")
    print(
        f"bound @{handle} nonce={nonce} order={receipt.get('order_id')} "
        f"-> {out_path} ({os.path.getsize(out_path)} bytes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
