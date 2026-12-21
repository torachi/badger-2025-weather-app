# Security

## Reporting a vulnerability

Please report vulnerabilities privately through
[GitHub's private vulnerability reporting](https://github.com/torachi/badger-2025-weather-app/security/advisories/new)
rather than in a public issue.

## Threat model

The app runs on a conference badge and talks to two public HTTPS APIs
(api.open-meteo.com and free.freeipapi.com). It holds no secrets of its own;
it reads the badge's Wi-Fi details from `secrets.py` only to connect.

**TLS certificates are not verified.** The badge firmware's
`urllib.urequest.urlopen` does not check certificates. Verified on a 2025
badge (firmware 2025-10-20, MicroPython 1.26.0): requests to
`https://self-signed.badssl.com/`, `https://expired.badssl.com/` and
`https://wrong.host.badssl.com/` all succeeded. On a hostile network (for
example a shared conference Wi-Fi), someone who can intercept traffic could
read the coordinates being requested and return forged forecasts or
locations. The app therefore treats every response as untrusted:

- response bodies are capped (32 KB for forecasts, 4 KB for the location);
- every number is checked to be finite and within a plausible range, and
  timestamps and UTC offsets are range-checked;
- any network or parsing failure is reported on screen and retried later
  instead of raising, because an uncaught exception stops the app;
- settings, cities and cached data loaded from `/state` are validated, so a
  damaged file cannot stop the app from starting.

The worst a forged response can do is show wrong weather or a wrong "Here"
city. You can switch the IP lookup off in **Settings > Location**.

## CI

The workflow runs with read-only repository permissions, does not persist
credentials, pins its actions to commit SHAs (updated by Dependabot), and
verifies the Font Awesome download against a SHA-256 checksum.
