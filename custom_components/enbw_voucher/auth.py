"""Auth0 PKCE helpers shared by the config flow and the coordinator."""
from __future__ import annotations

import base64
import hashlib
import os
import urllib.parse

import aiohttp

from .const import (
    AUDIENCE,
    AUTHORIZE_URL,
    CLIENT_ID,
    CUSTOM_SCOPE,
    REDIRECT_URI,
    SCOPE,
    TOKEN_URL,
)


class EnbwAuthError(Exception):
    """Login / token could not be obtained or was rejected."""


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def new_pkce() -> tuple[str, str]:
    """Return (code_verifier, code_challenge)."""
    verifier = _b64url(os.urandom(32))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


def random_state() -> str:
    return _b64url(os.urandom(16))


def build_authorize_url(code_challenge: str, state: str, nonce: str) -> str:
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "audience": AUDIENCE,
        "custom_scope": CUSTOM_SCOPE,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "state": state,
        "nonce": nonce,
    }
    return f"{AUTHORIZE_URL}?" + urllib.parse.urlencode(params)


def extract_code(redirect_url: str, expected_state: str | None = None) -> str:
    """Pull the ?code=... out of the pasted emob://... redirect URL."""
    redirect_url = redirect_url.strip()
    parsed = urllib.parse.urlparse(redirect_url)
    qs = urllib.parse.parse_qs(parsed.query)
    if "error" in qs:
        raise EnbwAuthError(
            qs.get("error_description", qs.get("error"))[0]
            if qs.get("error_description") or qs.get("error")
            else "authorization error"
        )
    code = qs.get("code", [None])[0]
    if not code:
        raise EnbwAuthError("No 'code' found in the pasted URL.")
    if expected_state is not None and qs.get("state", [None])[0] != expected_state:
        raise EnbwAuthError("State mismatch — paste the URL from the same login attempt.")
    return code


async def exchange_code(
    session: aiohttp.ClientSession, code: str, code_verifier: str
) -> dict:
    """Authorization-code → tokens. Returns the full token response."""
    payload = {
        "grant_type": "authorization_code",
        "client_id": CLIENT_ID,
        "code": code,
        "code_verifier": code_verifier,
        "redirect_uri": REDIRECT_URI,
    }
    async with session.post(TOKEN_URL, json=payload) as resp:
        data = await _json_or_raise(resp, "Code exchange")
    if not data.get("refresh_token"):
        raise EnbwAuthError(
            "No refresh_token returned — make sure 'offline_access' scope is present."
        )
    return data


async def refresh_access_token(
    session: aiohttp.ClientSession, refresh_token: str
) -> dict:
    """refresh_token → fresh tokens. Caller must persist a rotated refresh_token."""
    payload = {
        "grant_type": "refresh_token",
        "client_id": CLIENT_ID,
        "refresh_token": refresh_token,
    }
    async with session.post(TOKEN_URL, json=payload) as resp:
        return await _json_or_raise(resp, "Token refresh")


async def _json_or_raise(resp: aiohttp.ClientResponse, what: str) -> dict:
    if resp.status in (400, 401, 403):
        text = await resp.text()
        raise EnbwAuthError(f"{what} rejected ({resp.status}): {text[:200]}")
    resp.raise_for_status()
    return await resp.json()
