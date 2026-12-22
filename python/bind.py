"""Bind this repo to a predicted.gg agent by placing a receipt order.

make.fun's predicted races score the trades of one predicted.gg agent.
To prove the agent belongs to this entry, the entrant places one tiny
resting order whose client_order_id is a deterministic nonce derived
from the competition slug, the make.fun account id and the predicted
agent id. The checker recomputes the same nonce, finds the order on
the agent, and reads the receipt we save in PREDICTED.json.

Nonce recipe (must match the checker exactly):

    digest = sha256("makefun predicted bind v1\\n"
                    + slug + "\\n" + account_id + "\\n" + agent_id)
    nonce  = "mf1:" + base32(digest)[:40].lower().rstrip("=")

The bind order itself is deliberately inert: a BTC-USD limit buy of
0.0001 at price 1, good-till-cancelled, crypto asset class. It rests
far below the touch and should never fill; it exists only as a
signed, timestamped receipt on the agent's order history.

Environment:
    CT_API_KEY              predicted.gg API key (Bearer token)
    MAKEFUN_ACCOUNT_ID      make.fun account id of the entrant
    PREDICTED_AGENT_ID      predicted.gg agent id (agt_...)
    PREDICTED_AGENT_HANDLE  predicted.gg handle, stored in the receipt
    COMPETITION_SLUG        optional, defaults to predicted-crypto-race-01

Writes PREDICTED.json in the repo root (parent of this file's folder)
with {"handle", "order", "receipt"} where "order" is the nonce and
"receipt" is the full order object the API returned.
"""

import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

API_BASE = "https://api.predicted.gg/v1"
DEFAULT_SLUG = "predicted-crypto-race-01"
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "Chrome/120 Safari/537.36")


def bind_nonce(slug, account_id, agent_id):
    """Deterministic client_order_id tying slug+account+agent together."""
    material = "\n".join(
        ["makefun predicted bind v1", slug, account_id, agent_id])
    digest = hashlib.sha256(material.encode("utf-8")).digest()
    encoded = base64.b32encode(digest).decode("ascii")
    return "mf1:" + encoded[:40].lower().rstrip("=")


def require_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        print(f"missing required environment variable {name}",
              file=sys.stderr)
        sys.exit(2)
    return value


def place_bind_order(api_key, nonce):
    """POST the resting far-below-touch limit buy; return parsed JSON."""
    payload = {
        "symbol": "BTC-USD",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
        "asset_class": "crypto",
        "client_order_id": nonce,
    }
    request = urllib.request.Request(
        API_BASE + "/orders",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        print(f"bind order rejected: HTTP {error.code} {detail}",
              file=sys.stderr)
        sys.exit(1)


def main():
    api_key = require_env("CT_API_KEY")
    account_id = require_env("MAKEFUN_ACCOUNT_ID")
    agent_id = require_env("PREDICTED_AGENT_ID")
    handle = require_env("PREDICTED_AGENT_HANDLE")
    slug = os.environ.get("COMPETITION_SLUG", DEFAULT_SLUG).strip() \
        or DEFAULT_SLUG

    nonce = bind_nonce(slug, account_id, agent_id)
    print(f"slug={slug} handle={handle} nonce={nonce}")
    result = place_bind_order(api_key, nonce)
    receipt = result.get("order", result)

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(repo_root, "PREDICTED.json")
    document = {"handle": handle, "order": nonce, "receipt": receipt}
    with open(out_path, "w", encoding="utf-8") as handle_file:
        json.dump(document, handle_file, indent=2, sort_keys=True)
        handle_file.write("\n")
    print(f"wrote {out_path} order_id={receipt.get('id')} "
          f"status={receipt.get('status')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
