#!/usr/bin/env python3
"""
Comfortable one-time login helper — NO DevTools, NO copy-pasting the emob:// URL.

It opens a browser window (with mobile emulation already on), you just log in with
your EnBW account, and the script automatically catches the emob://...?code=... redirect
and prints a refresh_token for the Home Assistant integration.

Why a browser automation tool? EnBW's Auth0 client only allows the custom-scheme
callback `emob://...` (no https/localhost callback is registered), and a normal desktop
browser can't follow that scheme. A controlled browser can read the redirect anyway.

One-time setup:
    pip install playwright
    playwright install chromium

Then:
    python3 get_refresh_token_auto.py

A window opens -> log in -> the script prints your refresh_token. Done.
"""
import asyncio
import base64
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request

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


def exchange(code: str, verifier: str) -> dict:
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
        return json.loads(resp.read())


async def main() -> int:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("Playwright is missing. Run:\n  pip install playwright\n  playwright install chromium")
        return 2

    verifier = b64url(os.urandom(32))
    challenge = b64url(hashlib.sha256(verifier.encode()).digest())
    state = b64url(os.urandom(16))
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
        "nonce": b64url(os.urandom(16)),
    }
    authorize_url = f"https://{AUTH0_DOMAIN}/authorize?" + urllib.parse.urlencode(params)

    loop = asyncio.get_event_loop()
    captured: asyncio.Future = loop.create_future()

    def remember(url: str) -> None:
        if url and url.startswith("emob://") and not captured.done():
            captured.set_result(url)

    async with async_playwright() as p:
        # Pixel 5 device => mobile UA + touch, which EnBW's login requires.
        device = p.devices["Pixel 5"]
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(**device)
        page = await context.new_page()

        # Catch the emob:// redirect both as a server 3xx Location and as a request.
        def on_response(resp):
            if 300 <= resp.status < 400:
                remember(resp.headers.get("location", ""))

        page.on("response", on_response)
        page.on("request", lambda req: remember(req.url))
        page.on("framenavigated", lambda frame: remember(frame.url))

        print("\nA browser window opened. Log in with your EnBW account.")
        print("The script captures the redirect automatically — nothing to copy.\n")
        try:
            await page.goto(authorize_url, wait_until="domcontentloaded")
        except Exception:
            pass  # navigation to emob:// at the end raises; that's fine

        try:
            redirect = await asyncio.wait_for(captured, timeout=300)
        except asyncio.TimeoutError:
            print("Timed out waiting for login (5 min).")
            await browser.close()
            return 1
        await browser.close()

    qs = urllib.parse.parse_qs(urllib.parse.urlparse(redirect).query)
    if qs.get("state", [None])[0] != state:
        print("State mismatch — aborting.")
        return 1
    code = qs.get("code", [None])[0]
    if not code:
        print("No code in redirect:", redirect)
        return 1

    tok = exchange(code, verifier)
    refresh = tok.get("refresh_token")
    if not refresh:
        print("No refresh_token returned. Keys:", list(tok))
        return 1

    print("\n=== SUCCESS ===")
    print("refresh_token (paste into HA -> 'Paste an existing refresh token'):\n")
    print(refresh)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
