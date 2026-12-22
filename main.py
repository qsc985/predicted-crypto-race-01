#!/usr/bin/env python3
"""Sandbox entrypoint for predicted-crypto-race-01.

Calm Harbor Crypto trades live on predicted.gg outside the sandbox;
this program only copies the bind-by-receipt file PREDICTED.json to
/output/PREDICTED.json. Pure standard library, offline, no secrets.
"""

import os
import sys


def locate_bind_file():
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = (
        "/bot/PREDICTED.json",
        os.path.join(here, "PREDICTED.json"),
        os.path.join(os.getcwd(), "PREDICTED.json"),
    )
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def main():
    source = locate_bind_file()
    if source is None:
        print("PREDICTED.json not found", file=sys.stderr)
        return 1
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, "PREDICTED.json")
    with open(source, "rb") as handle:
        payload = handle.read()
    if not payload or len(payload) >= 16384:
        print(f"PREDICTED.json size out of range: {len(payload)}", file=sys.stderr)
        return 1
    with open(target, "wb") as handle:
        handle.write(payload)
    print(f"copied {len(payload)} bytes to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
