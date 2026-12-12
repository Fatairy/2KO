"""Gmail OAuth grant for the backend: authorize once, refresh before expiry.

The grant file (default ~/.config/2ko/gmail_grant.json, mode 0600) holds
{account_id, email, scopes, access_token, refresh_token, expiry}. `backend/mail.py`
reads it through `load_fresh_grant`, which refreshes the access token when it expires
within a minute. Standard library only. Tokens never enter the repo or the logs.
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPES = ["https://www.googleapis.com/auth/gmail.send", "https://www.googleapis.com/auth/gmail.readonly", "openid", "email"]
DEFAULT_GRANT = Path.home() / ".config" / "2ko" / "gmail_grant.json"
SUFFIX = ".apps.googleusercontent.com"


class GrantError(RuntimeError):
    pass


def client_credentials(env_file: Path | None = None) -> tuple[str, str]:
    """Client id/secret from the environment, else from KEY=VALUE lines in env_file."""
    cid = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "")
    secret = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "")
    if env_file and env_file.exists() and (not cid or not secret):
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, val = line.partition("=")
            if sep and key.strip() == "GOOGLE_OAUTH_CLIENT_ID":
                cid = cid or val.strip()
            elif sep and key.strip() == "GOOGLE_OAUTH_CLIENT_SECRET":
                secret = secret or val.strip()
    while cid.endswith(SUFFIX + SUFFIX):
        cid = cid[: -len(SUFFIX)]
    if not cid or not secret:
        raise GrantError("GOOGLE_OAUTH_CLIENT_ID / GOOGLE_OAUTH_CLIENT_SECRET are not set")
    return cid, secret


def post_form(fields: dict[str, str], opener=urllib.request.urlopen) -> dict[str, Any]:
    req = urllib.request.Request(TOKEN_URL, data=urllib.parse.urlencode(fields).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with opener(req, timeout=30) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise GrantError(f"token endpoint returned HTTP {exc.code}: {detail}") from exc


def id_token_claims(id_token: str, client_id: str) -> dict[str, Any]:
    """Claims of an ID token received directly from Google's token endpoint over TLS.

    Google allows skipping the signature check for a token obtained this way; the
    issuer, audience and expiry are still checked.
    """
    try:
        payload = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except Exception as exc:
        raise GrantError("the ID token could not be decoded") from exc
    if claims.get("iss") not in ("https://accounts.google.com", "accounts.google.com"):
        raise GrantError("ID token issuer is not Google")
    if claims.get("aud") != client_id:
        raise GrantError("ID token audience is not this OAuth client")
    if int(claims.get("exp", 0)) < time.time():
        raise GrantError("ID token has expired")
    return claims


def build_grant(tokens: dict[str, Any], client_id: str, mailbox: str) -> dict[str, Any]:
    claims = id_token_claims(tokens.get("id_token", ""), client_id)
    email = str(claims.get("email", "")).lower()
    if not claims.get("email_verified"):
        raise GrantError("the Google account's email is not verified")
    if email != mailbox.lower():
        raise GrantError(f"signed in as {email}, but the registered mailbox is {mailbox}")
    granted = set(tokens.get("scope", "").split())
    missing = [s for s in SCOPES[:2] if s not in granted]
    if missing:
        raise GrantError(f"Google did not grant {', '.join(missing)}; tick every permission on the consent screen")
    if not tokens.get("refresh_token"):
        raise GrantError("Google returned no refresh token; remove the app's access in the Google account and retry")
    return {
        "account_id": str(claims["sub"]), "email": email, "scopes": sorted(granted),
        "access_token": tokens["access_token"], "refresh_token": tokens["refresh_token"],
        "expiry": int(time.time()) + int(tokens.get("expires_in", 3600)),
    }


def write_private_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def refresh(grant: dict[str, Any], client_id: str, secret: str, opener=urllib.request.urlopen) -> dict[str, Any]:
    tokens = post_form({"client_id": client_id, "client_secret": secret, "grant_type": "refresh_token",
                        "refresh_token": grant["refresh_token"]}, opener=opener)
    out = dict(grant)
    out["access_token"] = tokens["access_token"]
    out["expiry"] = int(time.time()) + int(tokens.get("expires_in", 3600))
    return out


def load_fresh_grant(path: Path, env_file: Path | None = None, *, margin: int = 60,
                     opener=urllib.request.urlopen) -> dict[str, Any]:
    """Read the grant; refresh and rewrite it when the access token expires within `margin` seconds."""
    grant = json.loads(path.read_text(encoding="utf-8"))
    if grant.get("refresh_token") and int(grant.get("expiry", 0)) - margin <= time.time():
        cid, secret = client_credentials(env_file)
        grant = refresh(grant, cid, secret, opener=opener)
        write_private_json(path, grant)
    return grant


def set_env_lines(env_file: Path, values: dict[str, str]) -> None:
    """Set KEY=VALUE lines in env_file (create it 0600), keeping every other line."""
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
    lines = [l for l in lines if l.partition("=")[0].strip() not in values]
    lines += [f"{k}={v}" for k, v in values.items()]
    fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
