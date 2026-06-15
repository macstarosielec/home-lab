# Networking

How the lab is wired across home and cloud: one Tailscale mesh for all admin
traffic, Cloudflare for DNS, and Caddy as the single ingress on every host. The
topology diagrams live in [`architecture.md`](architecture.md); this doc is the
detail behind them.

## Contents

- [Tailscale mesh](#tailscale-mesh)
- [DNS layout](#dns-layout)
- [Ingress posture](#ingress-posture)

## Tailscale mesh

Every machine - home server, laptop, GPU workstation, and the two cloud VPS - sits
on one flat tailnet. It is a real mesh: there is no concentrator and no
port-forwarding, every node dials every other node directly over WireGuard. The
reasoning behind picking Tailscale at all is in
[`decisions/0002-tailscale-over-self-hosted-vpn.md`](decisions/0002-tailscale-over-self-hosted-vpn.md).

What the mesh actually carries:

- **SSH.** Public `:22` is closed on every host (UFW allows it only from the
  Tailscale CGNAT range `100.64.0.0/10`). All SSH rides the tailnet.
- **Wazuh agent to manager.** The cloud agents reach the home manager on
  `1514`/`1515` over the tailnet, never the public internet.
- **CI deploy.** The CI runner on the tooling VPS deploys to production over the
  production node's Tailscale address, not its public IP. So production SSH stays
  closed to the world even during a deploy.

**MagicDNS** is on, so all of the above reference nodes by stable name rather than
by `100.x` address. A node's address can change; its MagicDNS name does not. That
matters most for the CI deploy secret and for agent config, where a hardcoded IP is
a future outage waiting to happen.

**ACLs** are policy, not per-host firewall edits. Access between nodes lives in the
tailnet policy file, which is the layer I reach for first; UFW is the second,
host-local layer underneath it (see [Ingress posture](#ingress-posture) and
[`security.md`](security.md)).

**Why mesh and not hub-and-spoke:** a concentrator would be one more box to run, one
more public port to defend, and a single point of failure for all inter-host admin
traffic. Direct node-to-node connections have none of those properties. The trade
is a third-party control plane, which ADR 0002 covers.

## DNS layout

DNS for `example.com` lives in Cloudflare. The important distinction is which
records are proxied and which are DNS-only.

| Record kind | Cloudflare mode | Points at | Example |
|-------------|-----------------|-----------|---------|
| Home services | **DNS-only** (no proxy) | Home server LAN `<LAN_IP>` | `ai.example.com`, `search.example.com`, `wazuh.example.com` |
| Cloud services | Proxied / direct | Cloud VPS public IP | API and web subdomains |

Home services are deliberately **DNS-only A records to the LAN**. The hostname
resolves to the home server's private address, which is only reachable from inside
the network (or over the tailnet). Nothing about the home server is published to the
public internet through DNS.

That choice is what makes the **ACME DNS-01 challenge** the right fit at home. Caddy
proves control of the domain by writing a TXT record through the Cloudflare API -
not by answering an inbound HTTP request on `:80`. So a home service can hold a valid
public Let's Encrypt cert while being reachable only on the LAN, and one wildcard
covers every subdomain. Adding a service needs no new cert dance. Details and the
ADR are in [`../caddy/`](../caddy/) and
[`decisions/0001-caddy-as-reverse-proxy.md`](decisions/0001-caddy-as-reverse-proxy.md).

```mermaid
graph TB
    Client(("Client"))
    CF["Cloudflare DNS<br/>example.com zone"]
    LE["Let's Encrypt<br/>(ACME)"]

    subgraph home["Home server"]
        Caddy["Caddy"]
    end

    Client -->|"resolve *.example.com"| CF
    CF -->|"DNS-only A → &lt;LAN_IP&gt;"| Client
    Client -->|"HTTPS (LAN / tailnet only)"| Caddy
    Caddy -->|"DNS-01: write TXT via API"| CF
    LE -->|"verify TXT, issue cert"| Caddy
```

## Ingress posture

The rule across the whole fleet: Caddy is the only thing that terminates TLS, and
nothing administrative is exposed to the public internet.

- **Caddy is the sole ingress.** On each host one Caddy instance owns `:80`/`:443`.
  Every app port is published on `127.0.0.1` only; Caddy, on the host network,
  proxies to it. A `localhost` bind is not reachable from off-box regardless of the
  Docker-versus-UFW interaction (the gotcha is written up in
  [`security.md`](security.md)).
- **Public exposure is HTTPS-only.** UFW allows `443` (and `80` for the ACME redirect)
  publicly on the cloud VPS. The home server only exposes `80`/`443`, and even those
  resolve only on the LAN.
- **Admin is tailnet-only.** SSH, the Wazuh agent link, and CI deploy all ride the
  tailnet. None of them have a public listener.

The net effect: the public attack surface of the entire lab is HTTPS on the cloud
VPS and nothing else. Home has no public surface at all.
