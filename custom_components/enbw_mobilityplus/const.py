"""Constants for the EnBW mobility+ voucher integration."""

DOMAIN = "enbw_mobilityplus"

# Auth0 (public native client, PKCE) — extracted from EnBW mobility+ 9.0.0
AUTH0_DOMAIN = "myenergykey.com"
CLIENT_ID = "MCVlPomnunRHO86S3Ju1JUJENA8hEI4i"
TOKEN_URL = f"https://{AUTH0_DOMAIN}/oauth/token"
AUTHORIZE_URL = f"https://{AUTH0_DOMAIN}/authorize"
REDIRECT_URI = "emob://myenergykey.com/android/com.enbw.ev/callback"
AUDIENCE = "https://pro-login.enbw.com/"
SCOPE = "openid email offline_access"
CUSTOM_SCOPE = (
    "read:bsr:airship read:bsr:emp read:bsr:lms read:bsr:cmdm "
    "read:bsr:permission read:bsr:thunderhead read:bsr:smart-mobility "
    "read:bsr:mobilityplus-engage"
)

# EMP app API gateway — voucher/wallet lives under the "emobility-complete" API
# (j22.a() -> index 3), NOT engage-appapi.
API_BASE = "https://api.emp.emob-enbw.com/emobility-complete/api"
WALLET_URL = f"{API_BASE}/v2/voucher/wallet"
ACTIVE_URL = f"{API_BASE}/v2/chargings/active"
HISTORY_URL = f"{API_BASE}/v2/chargings/history"
# Remote-stop the running session. Needs only {"transactionId": ...} and the same
# auth as the read endpoints (unlike /v1/chargings/start, which requires a
# Firebase App Check token and is therefore not supported here).
STOP_URL = f"{API_BASE}/v1/chargings/stop"
CARDS_URL = f"{API_BASE}/v1/chargecard/list"
INVOICES_URL = f"{API_BASE}/v1/accounting/invoice/list"
BOOKINGS_URL = f"{API_BASE}/v1/accounting/bookings"
# The wallet is scoped to a charging account; the app sends a "charging-account-id"
# header taken from the active profile. We fetch it from here first.
PROFILES_URL = f"{API_BASE}/v1/profiles"

# Static gateway/app keys (not user secrets — baked into the app)
SUBSCRIPTION_KEY = "c7097f4712dd4c20aae95ff6ad95d171"
APP_API_KEY = "k385hjj5456rlqsnhjkhsh4dih"

APP_VERSION = "9.0.0 (build 428)"
VERSION_CODE = "428"

CONF_REFRESH_TOKEN = "refresh_token"
CONF_REDIRECT_URL = "redirect_url"

# Polling intervals
WALLET_UPDATE_MINUTES = 30
CHARGING_ACTIVE_SECONDS = 60       # while a session is running
CHARGING_IDLE_SECONDS = 600        # when nothing is charging
HISTORY_LIMIT = 5
