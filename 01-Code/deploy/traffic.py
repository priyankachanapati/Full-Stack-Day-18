"""Day 18: sends a little realistic traffic through the web container, including deliberate errors, so the
dashboard, the logs and the traces have something to show.

    python3 deploy/traffic.py [--ai] [--rounds N]

Signs in as the seeded agent (chen@example.com); SEED_PASSWORD is read from 01-Code/.env and never printed.
--ai also runs AI triage and the streaming chat (real model calls: uses tokens of the configured key).
Standard library only.
"""

import argparse
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def env() -> dict[str, str]:
    values = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


class Api:
    def __init__(self, base: str) -> None:
        self.base, self.token = base, None

    def call(self, method: str, path: str, body=None, form=None) -> tuple[int, bytes]:
        headers = {"Accept": "application/json"}
        data = None
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310 (local URL)
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ai", action="store_true", help="also make real model calls")
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()
    settings = env()
    api = Api(f"http://127.0.0.1:{os.getenv('WEB_PORT', settings.get('WEB_PORT', '8090'))}/api")
    status, body = api.call(
        "POST", "/token", form={"username": "chen@example.com", "password": settings["SEED_PASSWORD"]}
    )
    assert status == 200, f"sign-in failed: HTTP {status}"
    api.token = json.loads(body)["access_token"]
    for round_ in range(1, args.rounds + 1):
        print(f"round {round_}")
        print("  list tickets", api.call("GET", "/tickets?page_size=20")[0])
        print("  dashboard", api.call("GET", "/dashboard")[0])
        status, body = api.call(
            "POST",
            "/tickets",
            {
                "title": "VPN disconnects every 10 minutes",
                "description": "Since this morning the VPN client drops the connection about every "
                "ten minutes and I have to reconnect each time.",
            },
        )
        ticket = json.loads(body)["id"]
        print("  create ticket", status, ticket)
        print("  similar tickets", api.call("GET", f"/tickets/{ticket}/similar")[0])
        print("  knowledge search", api.call("GET", "/knowledge/search?q=vpn+keeps+dropping")[0])
        print("  deliberate 404 (unknown ticket)", api.call("GET", "/tickets/999999")[0])
        print("  deliberate 422 (empty title)", api.call("POST", "/tickets", {"title": ""})[0])
        saved, api.token = api.token, "not-a-valid-token"
        print("  deliberate 401 (bad token)", api.call("GET", "/tickets")[0])
        api.token = saved
        if args.ai:
            status, body = api.call("POST", f"/tickets/{ticket}/triage")
            result = json.loads(body)
            print(
                "  AI triage",
                status,
                result["status"],
                f"tokens in/out {result['usage']['input_tokens']}/{result['usage']['output_tokens']}",
                f"latency {result['latency_ms']} ms",
            )
            status, body = api.call(
                "POST",
                "/chat",
                {"messages": [{"role": "user", "content": "How do I reset my VPN client settings?"}]},
            )
            done = [json.loads(x) for x in body.decode().splitlines() if '"done"' in x]
            print("  AI chat", status, done[0]["usage"] if done else "no done event")
        status, body = api.call("GET", "/ops/llm-usage?days=7")
        report = json.loads(body)
        print(
            "  /ops/llm-usage",
            status,
            f"total tokens {report['total_tokens']}",
            f"estimated USD {report['total_estimated_cost_usd']}",
        )


if __name__ == "__main__":
    main()
