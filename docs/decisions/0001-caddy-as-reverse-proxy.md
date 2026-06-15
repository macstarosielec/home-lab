# 0001 - Caddy as the reverse proxy

## Context

Every host needs one TLS terminator in front of its services. The home server
fronts several `*.example.com` subdomains; each cloud VPS fronts an API plus its
static web bundle. I wanted automatic certificates, a wildcard at home, and a
config I can read at a glance. The candidates were Caddy, Traefik, and nginx.

## Decision

Caddy, one instance per host.

- **Auto-TLS by default.** Caddy issues and renews Let's Encrypt certs with no
  cron jobs and no manual cert files.
- **DNS-01 wildcard at home.** A custom build with the Cloudflare DNS plugin
  proves domain control over the Cloudflare API, so no home service ever has to
  be reachable on `:80` for a challenge, and one wildcard covers every subdomain.
- **Config is short.** A new service is a three-line block. nginx needs a server
  block plus separate certbot wiring; Traefik's label-driven model is more moving
  parts than a small static fleet needs.

## Consequences

- Adding a service is: bind its port to `127.0.0.1`, add a block, reload.
- The home build is a custom Caddy binary (DNS plugin), so upgrades rebuild rather
  than pull a stock image. Acceptable for the gain.
- No dynamic service discovery. With a handful of fixed services that is a feature,
  not a gap. If the fleet grew into dozens of churning containers, Traefik's
  label-based routing would start to pay off.

See [`../../caddy/`](../../caddy/) for the sanitized Caddyfiles.
