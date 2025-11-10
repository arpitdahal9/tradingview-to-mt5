import argparse
import hashlib
import hmac
import json
from pathlib import Path

import requests


def sign_payload(secret: str, payload: bytes) -> str:
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def load_payload(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def main() -> None:
    parser = argparse.ArgumentParser(description="Send a test TradingView webhook alert.")
    parser.add_argument("--url", default="http://localhost:8000/webhook/tradingview")
    parser.add_argument("--secret", required=True, help="TradingView webhook secret")
    parser.add_argument(
        "--payload",
        type=Path,
        default=Path(__file__).parent / "sample_alert.json",
        help="Path to JSON payload file",
    )

    args = parser.parse_args()
    payload_dict = load_payload(args.payload)
    payload_bytes = json.dumps(payload_dict).encode()

    signature = sign_payload(args.secret, payload_bytes)
    headers = {"Content-Type": "application/json", "X-Webhook-Signature": signature}

    response = requests.post(args.url, headers=headers, data=payload_bytes, timeout=10)
    print("Status:", response.status_code)
    try:
        print(response.json())
    except Exception:
        print(response.text)


if __name__ == "__main__":
    main()

