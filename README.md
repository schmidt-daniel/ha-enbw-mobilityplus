# EnBW mobility+ — Home Assistant integration

Brings your personal EnBW mobility+ data into Home Assistant: gift-card / voucher
balance, a live charging monitor, and account details from the app's private API.
Everything is read-only and scoped to your own account.

## Entities

**Vouchers** (gift cards / Gutscheinkarten, polled every 30 min)
- `sensor` total voucher balance — sum of the remaining balance across all vouchers
- one `sensor` per voucher — remaining balance, with code, valid-until and description as
  attributes

**Charging monitor** (polls fast while charging, slowly when idle)
- `binary_sensor` charging active
- `sensor` charging power (kW), charging energy (kWh), charging cost (€), charging duration
  (min), battery charge (%) — populated during an active session; the power sensor also
  carries location / operator / EVSE id as attributes
- `sensor` last session energy / cost / ended (from history) and charging cost this month
- `button` stop charging — remote-stops the running session (only available while a session
  is active). Starting a session remotely is not supported: the EnBW API gates `start` behind
  a Firebase App Check token that only the official app can produce.

**Account** (from the profile + billing endpoints, polled every 30 min)
- `sensor` active tariff, payment method, vehicle, charging cards (count), contract status
- `sensor` last invoice (€) and last booking (€), with date / number as attributes
- `binary_sensor` AutoCharge active

(Contract status and AutoCharge active are disabled by default — enable them in the entity
settings if you want them.)

## How auth works

The app authenticates via Auth0 (OAuth2 + PKCE), as a public client — no client secret.
Because it requests `offline_access`, you get a long-lived **refresh token**. The integration
stores only that refresh token and mints short-lived access tokens itself, persisting a
rotated refresh token automatically. The static gateway keys
(`Ocp-Apim-Subscription-Key`, `apiKey`) are baked into the integration.

> **Critical quirk:** EnBW only hands out the login `code` to a *mobile* browser. In a normal
> desktop browser the login dead-ends on a "Not logged in" page (shown in German as
> "Du bist nicht angemeldet") and no code is issued. The fix is to turn on **device / mobile
> emulation** in Chrome DevTools before logging in. Both setup paths below rely on this.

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
2. Open the **Network** tab and tick **"Preserve log"**.
3. Open the login link from HA and sign in.
4. You land on a "Not logged in" page — this is expected. In the Network log, filter for
   `emob` and copy the full `emob://...?code=...` URL (right-click → Copy link address).
5. Paste it into the HA form. HA exchanges the code and stores the refresh token.

The code is single-use and expires within a couple of minutes, so paste it promptly.

### Alternative A: comfortable auto-login (no DevTools, no copy-paste)

Run `python3 get_refresh_token_auto.py`. It opens a browser with mobile emulation already
on; you just log in, and it captures the `emob://...` redirect itself and prints a
`refresh_token`. One-time setup: `pip install playwright && playwright install chromium`.
Then in HA choose **"Paste an existing refresh token"** and paste what it prints.

### Alternative B: manual script

`python3 get_refresh_token.py` (same mobile-emulation + DevTools steps as the in-HA browser
login), then paste the printed `refresh_token` into HA's **"Paste an existing refresh token"**.

### Why not a plain https login URL?

The EnBW Auth0 client only whitelists the custom-scheme callback
`emob://myenergykey.com/android/com.enbw.ev/callback`. Every `https://` or `http://localhost`
callback is rejected ("Callback URL mismatch"), and new callbacks can only be added inside
EnBW's Auth0 tenant. So the `emob://` redirect is unavoidable — the auto-login script just
hides it from you. Email/password (ROPG) and device-code grants are both disabled for this
client, so interactive login is the only option.

If the token is ever revoked (e.g. you log out in the app, or Auth0 rotates it out), HA
raises a reauth prompt — just repeat the browser login.

## Notes / caveats

- Unofficial: this uses the app's private API. EnBW can change endpoints or keys at any time,
  or rate-limit / block clients. Use responsibly and only for your own account.
- All data comes from `https://api.emp.emob-enbw.com/emobility-complete/api`. Account-scoped
  endpoints additionally require a `charging-account-id` header, which the integration reads
  from your profile automatically.
- The charging monitor uses an adaptive poll interval — 60 s while a session is active, 600 s
  when idle — so it stays responsive during charging without hammering the API otherwise.
- Amounts are in the currency reported by the API (usually EUR). Timestamps are normalised
  from epoch to ISO in attributes.
- Some account fields (e.g. the charging-card `enabled` flag, contract-state shape, invoice /
  booking amounts) are derived from the app's DTOs and may need a tweak against your real
  data — if a sensor stays empty, open an issue with the raw attribute names.
- No external `requirements` — the integration uses Home Assistant's bundled `aiohttp`.

## Files

```
get_refresh_token.py          optional one-time manual login helper (not installed into HA)
get_refresh_token_auto.py     optional Playwright auto-login helper (not installed into HA)
hacs.json                     HACS metadata
info.md                       HACS info panel
custom_components/enbw_mobilityplus/
  manifest.json
  const.py          endpoints, gateway keys, Auth0 config, poll intervals
  auth.py           Auth0 PKCE: authorize URL, code exchange, token refresh
  api.py            shared API client (token handling, account-id bootstrap, GET helpers)
  coordinator.py    account coordinator (vouchers/cards/invoices/bookings) + charging coordinator
  __init__.py       entry setup, coordinators, platform forwarding
  sensor.py         voucher, charging and account sensors
  binary_sensor.py  charging-active and AutoCharge sensors
  config_flow.py    browser login (code exchange in HA) or paste refresh token, plus reauth
  strings.json, translations/{en,de}.json
```
