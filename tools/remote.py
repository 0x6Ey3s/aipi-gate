#!/usr/bin/env python3
"""Remote control for the laptop. Needs only Python, no installation.

    python remote.py 192.168.43.20 status
    python remote.py 192.168.43.20 disarm
    python remote.py 192.168.43.20 disarm --attack replay

The --attack modes test YOUR OWN AiPi Gate: each one must be refused.
"""

import argparse
import getpass
import hashlib
import hmac
import json
import os
import sys
import urllib.error
import urllib.request


def call(address: str, path: str, data: dict | None = None) -> tuple[int, dict]:
    body = None if data is None else json.dumps(data).encode()
    request = urllib.request.Request(f"http://{address}{path}", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def sign(password: str, nonce: str, order: str) -> str:
    return hmac.new(password.encode(), f"{nonce}:{order}".encode(), hashlib.sha256).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="AiPi Gate remote control")
    parser.add_argument("address", help="address of the Raspberry Pi, for example 192.168.43.20")
    parser.add_argument("order", choices=("arm", "disarm", "status"))
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--attack", choices=("no-password", "wrong-password", "replay"))
    args = parser.parse_args()
    address = f"{args.address}:{args.port}"

    try:
        _, answer = call(address, "/api/nonce")
        message = {"order": args.order, "nonce": answer["nonce"], "signature": ""}
        if args.attack == "wrong-password":
            message["signature"] = sign("123456", message["nonce"], args.order)
        elif args.attack != "no-password":
            password = os.environ.get("AIPIGATE_REMOTE_PASSWORD") or getpass.getpass("Remote password: ")
            message["signature"] = sign(password, message["nonce"], args.order)
        if args.attack == "replay":
            print("Valid order sent and recorded:", call(address, "/api/order", message))
            print("The same message is now sent again...")
        code, answer = call(address, "/api/order", message)
    except OSError as error:
        print(f"The Raspberry Pi does not answer: {error}")
        return 1
    print(f"{'ACCEPTED' if code == 200 else 'REFUSED'}: {answer.get('result') or answer.get('error')}")
    return 0 if code == 200 else 2


if __name__ == "__main__":
    sys.exit(main())
