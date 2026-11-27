#!/usr/bin/env python3
"""
One-time helper: perform the EnBW mobility+ Auth0 PKCE login and print a refresh_token
you can paste into the Home Assistant integration.

No root, no proxy needed — this talks to Auth0 directly, exactly like the app does.

Usage:
    python3 get_refresh_token.py

It prints an authorize URL. Log in in Chrome and grab the emob://...?code=... URL.

IMPORTANT — two things are required, or EnBW's login dead-ends on a
"Du bist nicht angemeldet" page and never issues the code:
  1. Use Chrome (not Safari) and open DevTools (F12).
  2. Turn ON device emulation (the phone icon / Ctrl+Shift+M). EnBW's post-login
     redirect only hands out the emob:// deep link to a *mobile* browser.
Then open the Network tab, tick "Preserve log", open the printed URL and log in.
In the Network log, filter for "emob" and copy the full
    emob://myenergykey.com/android/com.enbw.ev/callback?code=...
URL (right-click -> Copy link address) and paste it back here. The code is
single-use and short-lived, so paste it promptly.
"""
import base64
import hashlib
import os
import secrets
import sys
import urllib.parse
import urllib.request
import json

AUTH0_DOMAIN = "myenergykey.com"
CLIENT_ID = "MCVlPomnunRHO86S3Ju1JUJENA8hEI4i"
REDIRECT_URI = "emob://myenergykey.com/android/com.enbw.ev/callback"
AUDIENCE = "https://pro-login.enbw.com/"
SCOPE = "openid email offline_access"
CUSTOM_SCOPE = (
    "read:bsr:airship read:bsr:emp read:bsr:lms read:bsr:cmdm "
    "read:bsr:permission read:bsr:thunderhead read:bsr:smart-mobility "
    "read:bsr:mobilityplus-engage"
)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def main() -> int:
    verifier = b64url(os.urandom(32))
    challenge = b64url(hashlib.sha256(verifier.encode()).digest())
    state = b64url(os.urandom(16))
    nonce = b64url(os.urandom(16))

    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "audience": AUDIENCE,
        "custom_scope": CUSTOM_SCOPE,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
        "nonce": nonce,
    }
    authorize_url = f"https://{AUTH0_DOMAIN}/authorize?" + urllib.parse.urlencode(params)

    print("\nIn Chrome: open DevTools (F12), turn ON device emulation (Ctrl+Shift+M),")
    print("open the Network tab and tick 'Preserve log'. (Mobile emulation is REQUIRED.)")
    print("\n1) Open this URL and log in:\n")
    print(authorize_url)
    print(
        "\n2) You land on a 'Du bist nicht angemeldet' page — that's fine.\n"
        "   In the Network log, filter for 'emob', copy the full emob://...?code=... URL\n"
        "   (right-click -> Copy link address) and paste it here.\n"
    )
    redirect = input("Paste emob://... URL: ").strip()

    qs = urllib.parse.urlparse(redirect).query
    parsed = urllib.parse.parse_qs(qs)
    if "error" in parsed:
        print("Auth error:", parsed.get("error"), parsed.get("error_description"))
        return 1
    if parsed.get("state", [None])[0] != state:
        print("WARNING: state mismatch — aborting for safety.")
        return 1
    code = parsed.get("code", [None])[0]
    if not code:
        print("No 'code' found in the pasted URL.")
        return 1

    body = json.dumps(
        {
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": REDIRECT_URI,
        }
    ).encode()
    req = urllib.request.Request(
        f"https://{AUTH0_DOMAIN}/oauth/token",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        tok = json.loads(resp.read())

    refresh = tok.get("refresh_token")
    if not refresh:
        print("No refresh_token returned. Response keys:", list(tok))
        return 1

    print("\n=== SUCCESS ===")
    print("refresh_token (paste this into the Home Assistant integration):\n")
    print(refresh)
    print("\n(access_token expires in", tok.get("expires_in"), "s — the integration")
    print(" refreshes it automatically from the refresh_token above.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
