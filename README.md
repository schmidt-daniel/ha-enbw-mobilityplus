# EnBW mobility+ — Home Assistant integration

Shows the balance of your EnBW mobility+ gift cards / vouchers (Gutscheinkarten) as
Home Assistant sensors. Polls `v2/voucher/wallet` from the EnBW app API every 30 min.

Entities created:

**Vouchers**
- `sensor` total voucher balance (sum of remaining balance)
- one `sensor` per voucher — remaining balance (+ code, valid_until, description).

**Charging monitor** (polls fast while charging, slowly when idle)
- `binary_sensor` charging active
- `sensor` charging power (kW), charging energy (kWh), charging cost (€), charging duration
  (min), battery charge (%) — populated during an active session; the power sensor also carries
  location/operator/evse_id as attributes
- `sensor` last session energy / cost / ended (from history) and charging cost this month

**Account** (from the profile + billing endpoints)
- `sensor` active tariff, payment method, vehicle, charging cards (count), contract status
- `sensor` last invoice (€) and last booking (€), with date/number as attributes
- `binary_sensor` AutoCharge active

(Contract status and AutoCharge are disabled by default — enable them in the entity settings.)

## How auth works
The app authenticates via Auth0 (OAuth2 + PKCE), public client — no client secret. Because
the app requests `offline_access`, you get a long-lived **refresh_token**. The integration
stores only that refresh_token and mints short-lived access tokens itself (and persists a
rotated refresh_token automatically). Static gateway keys (`Ocp-Apim-Subscription-Key`,
`apiKey`) are baked into the integration.

> **Critical quirk:** EnBW only hands out the login `code` to a *mobile* browser. On a
> normal desktop browser the login ends on a "Du bist nicht angemeldet" page and no code
> is issued. The fix is to turn on **device/mobile emulation** in Chrome DevTools before
> logging in. Both setup paths below rely on this.

## Setup

### 1. Install the integration

**Via HACS (recommended)**
1. HACS → ⋮ (top right) → **Custom repositories**.
2. Repository: `https://github.com/schmidt-daniel/ha-enbw-mobilityplus`, Type: **Integration** → **Add**.
3. Open the new "EnBW mobility+" entry → **Download**.
4. **Restart Home Assistant.**

**Manual**
Copy the folder `custom_components/enbw_mobilityplus/` into your Home Assistant config dir:
```
<ha-config>/custom_components/enbw_mobilityplus/
```
Restart Home Assistant.

### 2. Add it — log in directly in HA (recommended)
Settings → Devices & Services → **Add Integration** → "EnBW mobility+" →
**"Log in via browser"**. HA shows a login link. Then, in **Chrome**:

1. Open DevTools (F12), turn on **device emulation** (phone icon / `Ctrl+Shift+M`).
2. Open the **Network** tab, tick **"Preserve log"**.
3. Open the login link from HA and sign in.
4. You land on "Du bist nicht angemeldet" — expected. In the Network log, filter `emob`
   and copy the full `emob://...?code=...` URL (right-click → Copy link address).
5. Paste it into the HA form. HA exchanges the code and stores the refresh token.

The code is single-use and expires in a couple of minutes, so paste promptly.

### Alternative A: comfortable auto-login (no DevTools, no copy-paste)
Run `python3 get_refresh_token_auto.py`. It opens a browser with mobile emulation already
on, you just log in, and it captures the `emob://...` redirect itself and prints a
`refresh_token`. One-time setup: `pip install playwright && playwright install chromium`.
Then in HA choose **"Paste an existing refresh token"** and paste what it prints.

### Alternative B: manual script
`python3 get_refresh_token.py` (same mobile-emulation + DevTools steps as the HA browser
login), then paste the printed `refresh_token` into HA's **"Paste an existing refresh token"**.

### Why not a plain https login URL?
The EnBW Auth0 client only whitelists the custom-scheme callback
`emob://myenergykey.com/android/com.enbw.ev/callback`. Every `https://` or `http://localhost`
callback is rejected ("Callback URL mismatch"), and new callbacks can only be added inside
EnBW's Auth0 tenant. So the `emob://` redirect is unavoidable — the auto-login script just
hides it from you.

If the token ever gets revoked (e.g. you log out in the app, or Auth0 rotates it out),
HA raises a reauth prompt — just repeat the browser login.

## Notes / caveats
- Unofficial: uses the app's private API. EnBW can change endpoints or keys at any time, or
  rate-limit/block clients. Use responsibly and only for your own account.
- The voucher wallet lives at `https://api.emp.emob-enbw.com/emobility-complete/api/v2/voucher/wallet`.
- `remainingAmount` is in the currency reported by `amountCurrency` (usually EUR).
- Timestamps (`validUntil`, `redeemedAt`) are normalised from epoch to ISO in attributes.
- No `requirements` — uses HA's bundled `aiohttp`.

## Files
```
get_refresh_token.py                     optional one-time login helper (not installed into HA)
custom_components/enbw_mobilityplus/
  manifest.json
  const.py          endpoints, keys, Auth0 config
  auth.py           Auth0 PKCE: authorize URL, code exchange, token refresh
  coordinator.py    token refresh + wallet polling
  __init__.py       entry setup
  sensor.py         total + per-voucher sensors
  config_flow.py    browser login (code exchange in HA) or paste refresh_token
  strings.json, translations/{en,de}.json
```
