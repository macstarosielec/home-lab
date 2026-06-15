# Architecture Decision Records

Short records of the "why" behind the key choices in this lab. Each one is a few
lines: context, the decision, and the consequences I accept. They are numbered and
append-only - if a decision changes, a new ADR supersedes the old one rather than
editing history.

| # | Decision | Why, in one line |
|---|----------|------------------|
| [0001](0001-caddy-as-reverse-proxy.md) | Caddy as the reverse proxy | Auto-TLS, DNS-01 wildcard, config you can read at a glance |
| [0002](0002-tailscale-over-self-hosted-vpn.md) | Tailscale over a self-hosted VPN | No port-forwarding, MagicDNS, ACLs, no concentrator |
| [0003](0003-local-ollama-over-hosted-llm-apis.md) | Local Ollama over hosted LLM APIs | Privacy, zero per-token cost, the GPU is already here |
| [0004](0004-shared-postgres-on-prod.md) | One shared Postgres on prod | Small fleet, lower overhead on a small VPS (with the trade-off noted) |
