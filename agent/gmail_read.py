"""Read the newest messages in the agent's Gmail inbox through the Gmail API.

Read-only: the only scope requested is gmail.readonly.
Standard library only. Client credentials come from .env (GOOGLE_OAUTH_CLIENT_ID,
GOOGLE_OAUTH_CLIENT_SECRET), falling back to the "google-workspace" env block in
the repo-root mcp.json. The refresh token is stored outside the repo at
~/.config/2ko/gmail_token.json with owner-only permissions.

    /usr/bin/python3 agent/gmail_read.py --count 3

The first run opens a browser for approval. Later runs reuse the stored token.
"""

from __future__ import annotations

import argparse
import base64
import http.server
import json
import os
import secrets
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN_PATH = Path.home() / ".config" / "2ko" / "gmail_token.json"
SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://gmail.googleapis.com/gmail/v1/users/me"


def load_client() -> tuple[str, str]:
    cid = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "")
    secret = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "")
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, val = line.partition("=")
            if not sep:
                continue
            key, val = key.strip(), val.strip()
            if key == "GOOGLE_OAUTH_CLIENT_ID":
                cid = cid or val
            elif key == "GOOGLE_OAUTH_CLIENT_SECRET":
                secret = secret or val
    mcp_file = ROOT / "mcp.json"
    if (not cid or not secret) and mcp_file.exists():
        block = json.loads(mcp_file.read_text(encoding="utf-8")).get("mcpServers", {}).get("google-workspace", {})
        env = block.get("env", {})
        cid = cid or env.get("GOOGLE_OAUTH_CLIENT_ID", "")
        secret = secret or env.get("GOOGLE_OAUTH_CLIENT_SECRET", "")
    if not cid or not secret or "YOUR_" in cid or "YOUR_" in secret:
        sys.exit("Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET in .env")
    suffix = ".apps.googleusercontent.com"
    if cid.endswith(suffix + suffix):
        # Copying the template value into the file tends to repeat the suffix.
        print(f"Warning: GOOGLE_OAUTH_CLIENT_ID repeats '{suffix}'. Using it once. Fix the stored value.")
        while cid.endswith(suffix + suffix):
            cid = cid[: -len(suffix)]
    return cid, secret


def post_form(url: str, fields: dict[str, str]) -> dict:
    body = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        sys.exit(f"Token request failed ({exc.code}): {exc.read().decode(errors='replace')[:300]}")


def save_refresh_token(refresh_token: str) -> None:
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(json.dumps({"refresh_token": refresh_token}), encoding="utf-8")
    os.chmod(TOKEN_PATH, 0o600)


def authorize(cid: str, secret: str) -> str:
    """Run the browser approval through a one-off loopback server and return an access token."""
    state = secrets.token_urlsafe(16)
    result: dict[str, str] = {}
    done = threading.Event()

    class Callback(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" not in query and "error" not in query:
                self.send_response(404)
                self.end_headers()
                return
            if query.get("state", [""])[0] != state:
                result["error"] = "state mismatch"
            else:
                result["code"] = query.get("code", [""])[0]
                result["error"] = query.get("error", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h3>Done. You can close this tab.</h3>".encode())
            done.set()

        def log_message(self, *args) -> None:  # keep the terminal quiet
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Callback)
    redirect = f"http://127.0.0.1:{server.server_port}/callback"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state,
    })
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("Approve read-only Gmail access in the browser window.")
    print("If nothing opens, paste this URL into your browser:")
    print(url)
    webbrowser.open(url)
    finished = done.wait(300)
    server.shutdown()
    if not finished:
        sys.exit("Timed out after 5 minutes waiting for approval.")
    if result.get("error"):
        sys.exit(f"Authorization failed: {result['error']}")
    tokens = post_form(TOKEN_URL, {
        "code": result["code"], "client_id": cid, "client_secret": secret,
        "redirect_uri": redirect, "grant_type": "authorization_code",
    })
    if "refresh_token" not in tokens:
        sys.exit("Google returned no refresh token. Remove the app's access in your Google account and retry.")
    save_refresh_token(tokens["refresh_token"])
    print(f"Token saved to {TOKEN_PATH}")
    return tokens["access_token"]


def access_token(cid: str, secret: str) -> str:
    if TOKEN_PATH.exists():
        refresh = json.loads(TOKEN_PATH.read_text(encoding="utf-8"))["refresh_token"]
        tokens = post_form(TOKEN_URL, {
            "client_id": cid, "client_secret": secret,
            "refresh_token": refresh, "grant_type": "refresh_token",
        })
        return tokens["access_token"]
    return authorize(cid, secret)


def api_get(path: str, token: str, params: dict[str, str] | None = None) -> dict:
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        sys.exit(f"Gmail API error {exc.code} on {path}: {exc.read().decode(errors='replace')[:300]}")


def header(message: dict, name: str) -> str:
    for h in message.get("payload", {}).get("headers", []):
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""


def plain_text(part: dict) -> str:
    """Return the first text/plain body found in a (possibly nested) MIME part."""
    data = part.get("body", {}).get("data")
    if part.get("mimeType") == "text/plain" and data:
        return base64.urlsafe_b64decode(data + "==").decode("utf-8", "replace")
    for sub in part.get("parts", []) or []:
        text = plain_text(sub)
        if text:
            return text
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=3, help="how many newest INBOX messages to show")
    parser.add_argument("--max-chars", type=int, default=800, help="body characters to print per message")
    args = parser.parse_args()

    cid, secret = load_client()
    token = access_token(cid, secret)
    listing = api_get("/messages", token, {"maxResults": str(args.count), "labelIds": "INBOX"})
    ids = [m["id"] for m in listing.get("messages", [])]
    if not ids:
        print("The INBOX is empty.")
        return
    for message_id in ids:
        msg = api_get(f"/messages/{message_id}", token, {"format": "full"})
        body = plain_text(msg.get("payload", {})).strip() or msg.get("snippet", "")
        print("-" * 70)
        print("From:   ", header(msg, "From"))
        print("To:     ", header(msg, "To"))
        print("Date:   ", header(msg, "Date"))
        print("Subject:", header(msg, "Subject"))
        print()
        print(body[: args.max_chars])


if __name__ == "__main__":
    main()
