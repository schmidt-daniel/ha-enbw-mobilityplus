# EnBW mobility+ Voucher

Brings your EnBW mobility+ gift card / voucher balance (Gutscheinkarten) into Home Assistant
as sensors.

- **Total voucher balance** sensor + one sensor per voucher (remaining amount, valid-until, code).
- Polls the EnBW app API every 30 minutes.
- Login happens inside Home Assistant (Auth0 / OAuth2 + PKCE); the integration stores only a
  refresh token and renews access tokens itself.

> Unofficial — uses the mobility+ app's private API. Only for your own account. EnBW may change
> or block it at any time.

See the [README](https://github.com/schmidt-daniel/ha-enbw-mobilityplus) for the one-time login steps.
