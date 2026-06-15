# home-lab

My home server and the small cloud setup that runs next to it. Ubuntu + Docker + Caddy, a local AI stack on an RTX 3080, a self-hosted Wazuh SIEM, and a Tailscale mesh that ties in my laptop, a second GPU workstation, and two cloud VPS running production APIs.

This repo documents how it is wired and why. Sanitized configs come in later phases. It is the infrastructure-as-documentation view, not a dump of the live setup.

> Public, sanitized repo. Host names are generic roles, and public / Tailscale (`100.x`) IPs are placeholders like `<HOME_TS_IP>` / `<PROD_IP>`. No secrets, tokens, or credentials.

## Table of contents

- [Highlights](#highlights)
- [Architecture](#architecture)
- [The home server](#the-home-server)
- [Services / stacks](#services--stacks)
- [The AI stack](#the-ai-stack)
- [Security and monitoring](#security-and-monitoring)
- [Networking](#networking)
- [Cloud](#cloud)
- [Design notes](#design-notes)
- [Repo layout](#repo-layout)

## Highlights

- **Local AI on an RTX 3080 (10 GB).** Ollama serves local models to a private Open WebUI at `ai.example.com`, with web search through a self-hosted SearXNG. A private, ChatGPT-style assistant with live web results and no third-party API.
- **Wazuh SIEM with AI triage.** Self-hosted Wazuh manager and dashboard, agents on every host (home and cloud), custom detection rules, and an AI step that runs high-severity alerts through a local LLM and posts the summary to chat. Backed by host hardening across the fleet. See [Security and monitoring](#security-and-monitoring).
- **One reverse proxy, auto-TLS.** Caddy fronts every service on `*.example.com` and renews Let's Encrypt certs over the Cloudflare DNS-01 challenge. No manual certs, no exposed origin ports.
- **Tailscale mesh.** Home server, laptop, a second GPU workstation, and the cloud VPS sit on one encrypted WireGuard network. SSH and admin traffic stay off the public internet.
- **Production in the cloud too.** Two cloud VPS run FastAPI services against a shared Postgres, behind Caddy, backed up nightly with restic, deployed from a self-hosted GitHub Actions runner. Same tailnet.

## Architecture

```mermaid
graph TB
    Internet(("Internet"))

    subgraph mesh["Tailscale mesh - encrypted WireGuard overlay"]
        direction TB

        subgraph home["Home server (Ubuntu 26.04, headless)"]
            direction TB
            HW["i9-9900K · RTX 3080 10GB · 64GB RAM"]
            Caddy["Caddy<br/>reverse proxy + auto-TLS<br/>*.example.com"]
            subgraph docker["Docker Compose stacks"]
                OWUI["Open WebUI<br/>ai.example.com"]
                SearX["SearXNG<br/>search.example.com"]
                Huly["Huly<br/>huly.example.com"]
                Wazuh["Wazuh SIEM<br/>wazuh.example.com"]
            end
            Ollama["Ollama (GPU)<br/>local LLMs on RTX 3080"]
            Caddy --> OWUI
            Caddy --> SearX
            Caddy --> Huly
            Caddy --> Wazuh
            OWUI --> Ollama
            OWUI --> SearX
        end

        Laptop["Laptop (macOS)"]
        Workstation["GPU workstation<br/>(RTX 5090 32GB)"]

        subgraph cloud["Cloud VPS"]
            direction TB
            Prod["Production VPS<br/>FastAPI APIs + shared Postgres + Caddy"]
            Tools["Tooling VPS<br/>CI runner · log-receiver · status page"]
            Tools -->|deploy over tailnet| Prod
        end
    end

    Internet -->|"443 (Cloudflare DNS)"| Caddy
    Internet -->|"443"| Prod
    Laptop -.ssh.-> home
    Laptop -.ssh.-> Prod
    Workstation -.-> home
```

More diagrams (network topology, request flow, mesh detail) are in [`docs/architecture.md`](docs/architecture.md).

## The home server

| Component | Spec |
|-----------|------|
| CPU | Intel i9-9900K (8C / 16T) |
| GPU | NVIDIA RTX 3080, 10 GB GDDR6X |
| RAM | 64 GB DDR4 |
| Storage | 2 TB NVMe (Ubuntu) |
| Motherboard | Gigabyte Z390 Aorus Master |
| Network | 1 GbE, static LAN IP `<LAN_IP>` |
| OS | Ubuntu Server 26.04 LTS (headless) |

Services run as Docker Compose stacks under `~/docker/`. Ollama and Tailscale run natively under systemd, for direct GPU and kernel access.

## Services / stacks

Every HTTP service sits behind Caddy on an `*.example.com` subdomain. Origin ports bind to `localhost`; Caddy is the only ingress.

| Service | Purpose | Domain |
|---------|---------|--------|
| Open WebUI | Private chat UI over local LLMs, with web search | `ai.example.com` |
| SearXNG | Self-hosted meta-search; web-search backend for Open WebUI | `search.example.com` |
| Ollama | Local LLM inference (GPU) | internal (`:11434`) |
| Huly | Self-hosted project / issue tracker | `huly.example.com` |
| Wazuh | SIEM / security monitoring (manager + dashboard) | `wazuh.example.com` |
| Caddy | Reverse proxy + automatic TLS | ingress (`:80/:443`) |
| cloudflared | Cloudflare Tunnel for selected public exposure | - |

## The AI stack

The RTX 3080 runs local models through Ollama: gemma4 as the daily driver, qwen3 variants for reasoning and fast coding, and a Devstral variant for security and coding work, plus custom long-context (32K-64K) agent Modelfiles. Open WebUI is the front-end and routes web search to SearXNG over an internal Docker network, so answers can use live results without sending queries to an outside API. A second GPU workstation (RTX 5090, 32 GB) runs larger 128K-context models when I need the VRAM.

Full breakdown in [`docs/ai-stack.md`](docs/ai-stack.md) (Phase 2).

## Security and monitoring

Self-hosted Wazuh is the backbone, and it is the piece I am most proud of.

- **Manager + dashboard** run at home (`wazuh.example.com`), with **agents on every host** (the home server and both cloud VPS).
- **Custom detection rules** on top of the defaults. For example, rules over Supabase auth audit events: signup floods, password-recovery floods, bulk deletes, MFA changes.
- **AI triage.** A small webhook receiver passes severity 7+ alerts to a local LLM through Ollama; anything it scores high is pushed to a chat channel. The setup script ships in [`scripts/`](scripts/) (sanitized).
- **Host hardening** across every machine: SSH over Tailscale only, UFW, fail2ban, no public admin surface.

Full write-up in [`docs/wazuh.md`](docs/wazuh.md) and [`docs/security.md`](docs/security.md) (Phase 2).

## Networking

- Tailscale links every machine on a private WireGuard overlay: the home server, my laptop, a GPU workstation, and the two cloud VPS. Tailscale IPs are placeheld.
- DNS for `example.com` lives in Cloudflare. Home services use DNS-only A records to the LAN; Caddy's ACME DNS-01 challenge runs over the Cloudflare API.
- Ingress is narrow on purpose: Caddy terminates TLS, app ports bind to `localhost`, and admin access (SSH, Wazuh agent to manager) runs over the tailnet, not the public internet.

More in [`docs/networking.md`](docs/networking.md) (Phase 2) and [`docs/architecture.md`](docs/architecture.md).

## Cloud

Production does not run at home. It lives on two cloud VPS, joined to the same Tailscale mesh.

| Host | Role | Spec |
|------|------|------|
| Production VPS | API stack + staging + shared DB + Caddy | 4 vCPU / 7.6 GB (EU) |
| Tooling VPS | CI runner · log ingestion · status page · Caddy | 2 vCPU / 3.7 GB (EU) |

The production VPS runs several FastAPI services (each in its own container on `:8000`, mapped to distinct host ports) against one shared Postgres and a shared Redis on a dedicated Docker network. Caddy fronts them with a consistent `handle_path /api/*` pattern and serves static web bundles. The tooling VPS runs a self-hosted GitHub Actions runner (it deploys to production over the tailnet, never a public IP), a log-receiver, and an Uptime Kuma status page at `status.example.com`. Both back up nightly with restic to off-site storage, and SSH is reachable only over Tailscale.

## Design notes

Keep the blast radius small, keep personal data at home, keep ops boring.

- **One ingress, auto-TLS.** Caddy + DNS-01, so no manual certs and no exposed origin ports.
- **Mesh over port-forwarding.** Tailscale drops the public SSH surface.
- **Local AI.** Private, no per-token cost, and the GPU is already here.
- **Cloud only where it earns it.** Public APIs run in the cloud; everything personal stays at home.

Longer write-ups and decision records go in [`docs/`](docs/) (Phase 2+).

## Repo layout

```
.
├── README.md            # you are here
├── docs/                # architecture, networking, AI stack, Wazuh, security, ADRs
│   ├── architecture.md  # deeper Mermaid diagrams (done)
│   ├── wazuh.md         # SIEM: manager, agents, AI triage (Phase 2)
│   ├── security.md      # host hardening (Phase 2)
│   └── decisions/       # Architecture Decision Records (Phase 2)
├── stacks/              # sanitized Docker Compose stacks (Phase 2)
├── caddy/               # sanitized Caddyfiles (Phase 2)
├── scripts/             # ops scripts, incl. the Wazuh AI triage setup (Phase 2)
└── assets/              # diagrams, screenshots
```
