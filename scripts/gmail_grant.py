"""Authorize the backend to send and read Gmail for the registered team mailbox.

    python3 scripts/gmail_grant.py --mailbox 2koteamlio@gmail.com          # one browser sign-in
    python3 scripts/gmail_grant.py --mailbox 2koteamlio@gmail.com --check  # refresh + show status

Asks Google for gmail.send, gmail.readonly, openid and email. Checks the ID token's verified
email equals --mailbox, writes the grant to ~/.config/2ko/gmail_grant.json (0600) and sets
GMAIL_TOKEN_FILE and GMAIL_ACCOUNT_ID in the repo .env. Prints no tokens.
"""
from __future__ import annotations

import argparse
import http.server
import secrets
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend import gmail_grant as gg  # noqa: E402

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"


def authorize(cid: str, secret: str, mailbox: str) -> dict:
    state = secrets.token_urlsafe(16)
    result: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if not self.path.startswith("/callback"):
                self.send_response(404); self.end_headers(); return
            result.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "Done. You can close this tab." if "code" in result else f"Google said: {result.get('error', 'no code')}"
            self.wfile.write(f"<p style='font:16px sans-serif'>{msg}</p>".encode())

        def log_message(self, *args) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{server.server_port}/callback"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": " ".join(gg.SCOPES),
        "access_type": "offline", "prompt": "consent", "state": state, "login_hint": mailbox,
        "include_granted_scopes": "true",
    })
    print(f"Sign in as {mailbox} and allow sending and reading mail.")
    print("If no browser opens, paste this URL into one:\n" + url)
    threading.Thread(target=lambda: webbrowser.open(url), daemon=True).start()
    while "code" not in result and "error" not in result:
        server.handle_request()
    if result.get("state") != state:
        sys.exit("State mismatch; start again.")
    if "error" in result:
        sys.exit(f"Google refused: {result['error']}")
    tokens = gg.post_form({"code": result["code"], "client_id": cid, "client_secret": secret,
                           "redirect_uri": redirect, "grant_type": "authorization_code"})
    return gg.build_grant(tokens, cid, mailbox)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mailbox", required=True, help="the registered team Gmail address")
    ap.add_argument("--grant-file", default=str(gg.DEFAULT_GRANT))
    ap.add_argument("--env-file", default=str(ROOT / ".env"))
    ap.add_argument("--check", action="store_true", help="refresh the stored grant and report its status")
    args = ap.parse_args()
    grant_path, env_path = Path(args.grant_file).expanduser(), Path(args.env_file)
    try:
        cid, secret = gg.client_credentials(env_path)
        if args.check:
            grant = gg.load_fresh_grant(grant_path, env_path, margin=10**9)
        else:
            grant = authorize(cid, secret, args.mailbox)
            gg.write_private_json(grant_path, grant)
            gg.set_env_lines(env_path, {"GMAIL_TOKEN_FILE": str(grant_path), "GMAIL_ACCOUNT_ID": grant["account_id"]})
    except gg.GrantError as exc:
        sys.exit(f"Grant failed: {exc}")
    print(f"OK: grant for {grant['email']} at {grant_path}")
    print("Scopes:", ", ".join(s.rsplit('/', 1)[-1] for s in grant["scopes"]))
    print(f"GMAIL_TOKEN_FILE and GMAIL_ACCOUNT_ID are set in {env_path}" if not args.check else "Access token refreshed.")


if __name__ == "__main__":
    main()
