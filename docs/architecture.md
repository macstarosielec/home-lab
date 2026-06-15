# Architecture

Deeper diagrams for the home lab and its cloud footprint. Host names are generic roles. All public and Tailscale (`100.x`) addresses are placeholders (`<HOME_TS_IP>`, `<PROD_IP>`, ...); the private LAN address is shown as `<LAN_IP>`.

## Contents

- [Network topology](#network-topology)
- [Reverse proxy / request flow](#reverse-proxy--request-flow)
- [Tailscale mesh](#tailscale-mesh)

## Network topology

The home network terminates at the home server; production lives on two cloud VPS. The Tailscale overlay is the only thing that spans both. Public ingress is HTTPS-only and narrow.

```mermaid
graph TB
    subgraph homenet["Home LAN"]
        Router["Router / gateway"]
        Home["Home server<br/>static <LAN_IP><br/>Ubuntu 26.04, RTX 3080"]
        Router --> Home
    end

    subgraph cloud["Cloud VPS"]
        Prod["Production VPS<br/>public <PROD_IP>"]
        Tools["Tooling VPS<br/>public <TOOLS_IP>"]
    end

    CF["Cloudflare DNS<br/>example.com zone"]
    Net(("Internet"))

    Net --> CF
    CF -->|"DNS-only A → LAN"| Home
    CF -->|"proxied → public IP"| Prod
    Net -->|"443"| Prod
    Net -->|"443"| Tools

    Home -. tailnet .- Prod
    Home -. tailnet .- Tools
    Prod -. tailnet .- Tools
```

**Ingress posture**

- Home: only `80`/`443` reach Caddy; every app port binds to `localhost`. SSH is tailnet-only.
- Cloud: UFW allows `443` (and `80` for ACME redirects) publicly; SSH and inter-host admin traffic (CI deploy, Wazuh agent to manager) ride the tailnet.

## Reverse proxy / request flow

A single Caddy instance per host is the only TLS terminator. Certificates are issued automatically: Cloudflare DNS-01 at home, Let's Encrypt HTTP/TLS in the cloud.

```mermaid
sequenceDiagram
    participant U as Client
    participant CF as Cloudflare DNS
    participant C as Caddy (home server)
    participant S as Service (localhost:PORT)
    participant O as Ollama (GPU)

    U->>CF: resolve ai.example.com
    CF-->>U: <LAN_IP>
    U->>C: HTTPS GET ai.example.com
    Note over C: TLS via Let's Encrypt<br/>(Cloudflare DNS-01)
    C->>S: reverse_proxy localhost:3000
    S->>O: inference request (:11434)
    O-->>S: tokens
    S-->>C: response
    C-->>U: HTTPS response
```

In the cloud the pattern is the same shape, with an API-aware split:

```mermaid
graph LR
    Client(("Client")) -->|443| Caddy["Caddy (production VPS)"]
    Caddy -->|"handle_path /api/*"| API["uvicorn :800X<br/>(FastAPI container)"]
    Caddy -->|"/ (static)"| WWW["/var/www/&lt;app&gt;-web"]
    API --> PG[("shared Postgres")]
    API --> Redis[("shared Redis")]
```

Each API container listens on `:8000` internally and is mapped to a distinct host port (`:8000`, `:8002`, ...); all live on one shared Docker network so they can resolve the shared Postgres and Redis by name.

## Tailscale mesh

One flat WireGuard overlay joins home and cloud. There is no VPN concentrator and no port-forwarding: every node dials every other node directly.

```mermaid
graph TB
    subgraph tailnet["Tailnet (100.x overlay)"]
        Home["Home server<br/>&lt;HOME_TS_IP&gt;<br/>Wazuh manager · Huly · AI"]
        Laptop["Laptop<br/>&lt;LAPTOP_TS_IP&gt;<br/>macOS"]
        Workstation["GPU workstation<br/>&lt;WORKSTATION_TS_IP&gt;<br/>RTX 5090"]
        Prod["Production VPS<br/>&lt;PROD_TS_IP&gt;"]
        Tools["Tooling VPS<br/>&lt;TOOLS_TS_IP&gt;"]
    end

    Laptop -->|ssh| Home
    Laptop -->|ssh| Prod
    Laptop -->|ssh| Tools
    Tools -->|"ssh deploy"| Prod
    Prod -->|"Wazuh agent → manager"| Home
    Tools -->|"Wazuh agent → manager"| Home
```

**Why mesh:** admin access (SSH, CI deploy, SIEM agent traffic) never appears on the public internet. The CI runner on the tooling VPS deploys to the production VPS over its Tailscale address, not the public one, so production SSH stays closed to the world.
