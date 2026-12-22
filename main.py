"""Sandbox entrypoint for the predicted-crypto-race-01 entry.

The grader runs this file in a bare sandbox. Its only job is to place
the bind-by-receipt document where the checker expects it:
``/output/PREDICTED.json``.

The receipt normally ships inside the bot image at
``/bot/PREDICTED.json``; when running from a plain checkout it sits
next to this file instead. Both locations are tried, in that order,
and the first one that exists is copied byte for byte so the receipt
the checker hashes is exactly the one that was committed.

Standard library only: the sandbox has no third-party packages.
"""

import hashlib
import json
import os
import sys

# Candidate source locations, most specific first. The image layout
# wins over the checkout layout because that is what the grader sees.
CANDIDATES = (
    "/bot/PREDICTED.json",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json"),
)

OUTPUT_DIR = "/output"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "PREDICTED.json")


def find_receipt():
    """Return the first existing receipt path, or None."""
    for path in CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def main():
    source = find_receipt()
    if source is None:
        print("PREDICTED.json not found in /bot or beside main.py",
              file=sys.stderr)
        return 1
    # Sanity-check the receipt before publishing it: it must be valid
    # JSON carrying the agent handle and the bind order nonce, or the
    # checker would reject the entry for a malformed receipt anyway.
    with open(source, "rb") as receipt_file:
        payload = receipt_file.read()
    try:
        document = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        print(f"receipt is not valid JSON: {error}", file=sys.stderr)
        return 1
    if not document.get("handle") or not document.get("order"):
        print("receipt is missing handle/order fields", file=sys.stderr)
        return 1

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_PATH, "wb") as output_file:
        output_file.write(payload)
    digest = hashlib.sha256(payload).hexdigest()[:16]
    print(f"copied {source} -> {OUTPUT_PATH} ({len(payload)} bytes, "
          f"handle={document['handle']}, sha256[:16]={digest})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
