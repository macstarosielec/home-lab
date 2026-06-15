# caddy/

Sanitized Caddyfiles. Caddy is the only TLS terminator on each host. Domains are
`example.com`, and ACME emails, API tokens, and any basic-auth hashes are
placeholders.

## Files

| File | Host | Notes |
|------|------|-------|
| `Caddyfile.home` | Home server | Cloudflare DNS-01 wildcard auto-TLS for `*.example.com` |
| `Caddyfile.cloud` | Production VPS | `handle_path /api/*` split: API container + static web on one hostname |
| `Caddyfile.tools` | Tooling VPS | Public status page (Uptime Kuma) + log-receiver |

## Home server: DNS-01 wildcard auto-TLS

The interesting bit. A custom Caddy build with the Cloudflare DNS plugin issues
and renews Let's Encrypt certs over the **DNS-01** challenge:

```
{
    email <ACME_EMAIL>
    acme_dns cloudflare {env.CLOUDFLARE_API_TOKEN}
}
```

Why DNS-01 instead of HTTP-01:

- No service ever has to be reachable on `:80` for a challenge. Home services use
  DNS-only A records pointing at the LAN; Caddy proves control of the domain
  through the Cloudflare API, not an inbound HTTP request.
- It works for a wildcard, so adding a subdomain is just another block in the
  Caddyfile - no new cert dance.

Caddy runs in Docker with `network_mode: host`, so each `reverse_proxy
localhost:PORT` reaches a host-published app port (every app port is bound to
`127.0.0.1`; Caddy is the only ingress). The Cloudflare token is supplied via the
environment and stored in a password manager, never in the file.

Adding a service is two steps: publish its port on `127.0.0.1`, add a
`subdomain.example.com { reverse_proxy localhost:PORT }` block, reload.

## Cloud: the `handle_path /api/*` pattern

The cloud Caddyfile is in [`Caddyfile.cloud`](Caddyfile.cloud). Each production
host runs one Caddy that splits API from static:

```
api.example.com {
    handle_path /api/* {
        reverse_proxy localhost:800X      # FastAPI / uvicorn container
    }
    handle {
        root * /var/www/<app>-web
        file_server
    }
}
```

`handle_path` strips the `/api` prefix before proxying, so the FastAPI app sees
clean routes while the same hostname also serves the static web bundle. Several
API containers each listen on `:8000` internally and map to distinct host ports.
See [`../docs/architecture.md`](../docs/architecture.md) for the request-flow
diagram.

## Tooling VPS: status page and logs

[`Caddyfile.tools`](Caddyfile.tools) is the simplest of the three: a public Uptime
Kuma status page and the log-receiver, each a plain `reverse_proxy` to a localhost
port, with auto-TLS over the HTTP/TLS challenge.

```
status.example.com {
    redir / /status/default 302
    reverse_proxy localhost:3001
}
logs.example.com {
    reverse_proxy localhost:8100
}
```
