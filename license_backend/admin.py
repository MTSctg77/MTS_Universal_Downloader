import argparse
import getpass
import json
import os
import sys
from collections.abc import Sequence
from typing import Any, cast
from urllib.parse import quote, urlsplit

import requests


def validate_server_url(server: str) -> str:
    server = server.strip().rstrip("/")
    parsed = urlsplit(server)
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise SystemExit("The licensing server URL must not contain credentials or query data.")
    if parsed.scheme == "https" and parsed.netloc:
        return server
    if (
        parsed.scheme == "http"
        and parsed.hostname in ("localhost", "127.0.0.1", "::1")
        and parsed.port
    ):
        return server
    raise SystemExit("Use an HTTPS licensing server URL (HTTP is allowed for localhost only).")


def build_parser():
    parser = argparse.ArgumentParser(description="Manage downloader licensing accounts.")
    parser.add_argument(
        "--server",
        default=os.environ.get("MTS_LICENSE_API_URL", ""),
        help="Licensing API base URL (or set MTS_LICENSE_API_URL).",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-account")
    create.add_argument("email")
    create.add_argument("--plan", choices=("monthly", "yearly", "lifetime"), default="monthly")
    create.add_argument("--devices", type=int, default=1)
    create.add_argument("--valid-until", help="Timezone-aware ISO date; omitted means activation starts on first login.")

    update = commands.add_parser("update-account")
    update.add_argument("email")
    update.add_argument("--set-password", action="store_true")
    update.add_argument("--plan", choices=("monthly", "yearly", "lifetime"))
    update.add_argument("--devices", type=int)
    update.add_argument("--valid-until", help="Timezone-aware ISO date.")
    update.add_argument("--clear-expiry", action="store_true")
    update.add_argument("--enabled", choices=("yes", "no"))

    show = commands.add_parser("show-account")
    show.add_argument("email")

    devices = commands.add_parser("list-devices")
    devices.add_argument("email")

    revoke = commands.add_parser("revoke-device")
    revoke.add_argument("email")
    revoke.add_argument("device_id")

    activate = commands.add_parser("activate-device")
    activate.add_argument("email")
    activate.add_argument("device_id")
    return parser


def request_json(
    method: str,
    url: str,
    headers: dict[str, str],
    payload: dict[str, object] | None = None,
) -> dict[str, Any]:
    response = requests.request(
        method,
        url,
        headers=headers,
        json=payload,
        timeout=(5, 15),
        allow_redirects=False,
    )
    try:
        raw_body: Any = response.json()
    except ValueError:
        raw_body = {}
    if not isinstance(raw_body, dict):
        raw_body = {}
    body = cast(dict[str, Any], raw_body)
    if not response.ok or response.is_redirect:
        detail = body.get("detail", response.reason)
        raise RuntimeError(f"Licensing API returned HTTP {response.status_code}: {detail}")
    return body


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    server = validate_server_url(args.server)
    if not server:
        raise SystemExit("Set MTS_LICENSE_API_URL or pass --server.")
    admin_token = os.environ.get("MTS_LICENSE_ADMIN_TOKEN") or getpass.getpass(
        "Administrator token: "
    )
    headers = {"X-Admin-Token": admin_token}

    if args.command == "create-account":
        password = getpass.getpass("New account password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            raise SystemExit("Passwords do not match.")
        payload: dict[str, object] = {
            "email": args.email,
            "password": password,
            "plan": args.plan,
            "device_limit": args.devices,
        }
        if args.valid_until:
            payload["valid_until"] = args.valid_until
        result = request_json("POST", f"{server}/admin/accounts", headers, payload)
    elif args.command == "update-account":
        payload: dict[str, object] = {}
        if args.set_password:
            password = getpass.getpass("New account password: ")
            confirmation = getpass.getpass("Confirm password: ")
            if password != confirmation:
                raise SystemExit("Passwords do not match.")
            payload["password"] = password
        if args.plan:
            payload["plan"] = args.plan
        if args.devices is not None:
            payload["device_limit"] = args.devices
        if args.valid_until:
            payload["valid_until"] = args.valid_until
        if args.clear_expiry:
            payload["valid_until"] = None
        if args.enabled:
            payload["enabled"] = args.enabled == "yes"
        if not payload:
            raise SystemExit("Specify at least one account field to update.")
        encoded_email = quote(args.email, safe="")
        result = request_json(
            "PATCH", f"{server}/admin/accounts/{encoded_email}", headers, payload
        )
    elif args.command == "show-account":
        encoded_email = quote(args.email, safe="")
        result = request_json(
            "GET", f"{server}/admin/accounts/{encoded_email}", headers
        )
    elif args.command == "list-devices":
        encoded_email = quote(args.email, safe="")
        result = request_json(
            "GET", f"{server}/admin/accounts/{encoded_email}/devices", headers
        )
    elif args.command == "revoke-device":
        encoded_email = quote(args.email, safe="")
        encoded_device_id = quote(args.device_id, safe="")
        result = request_json(
            "DELETE",
            f"{server}/admin/accounts/{encoded_email}/devices/{encoded_device_id}",
            headers,
        )
    else:
        encoded_email = quote(args.email, safe="")
        encoded_device_id = quote(args.device_id, safe="")
        result = request_json(
            "POST",
            f"{server}/admin/accounts/{encoded_email}/devices/{encoded_device_id}/activate",
            headers,
        )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (requests.RequestException, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error
