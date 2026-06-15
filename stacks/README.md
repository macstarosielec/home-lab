# stacks/

Sanitized Docker Compose stacks, one folder per stack. These are scrubbed copies of
what runs under `~/docker/` on the home server and on the cloud VPS: no `.env`
values, no secrets, no real hostnames or IPs - placeholders only. Copy
[`../.env.example`](../.env.example) to `.env` and fill in real values on the host.

## Stacks

| Folder | Host | What it is |
|--------|------|------------|
| [`open-webui/`](open-webui/) | Home server | Private chat front-end over local Ollama, with web search |
| [`searxng/`](searxng/) | Home server | Self-hosted meta-search; the web-search backend for Open WebUI |
| [`uptime-kuma/`](uptime-kuma/) | Tooling VPS | Availability monitoring and the public status page |

## The AI stack (Open WebUI + SearXNG)

These two stacks form the AI front-end. The point worth understanding is the network
split:

- **Ollama is not in compose.** It runs natively under systemd on the host for
  direct GPU access (RTX 3080). Open WebUI reaches it through the host gateway at
  `:11434`. Putting it in a container would add a GPU-passthrough layer for no gain.
  See [`../docs/ai-stack.md`](../docs/ai-stack.md) and ADR
  [`0003`](../docs/decisions/0003-local-ollama-over-hosted-llm-apis.md).
- **A shared `ai-stack` network** joins Open WebUI and SearXNG so Open WebUI can call
  search by container name (`http://searxng:8080`). Search queries stay on the host;
  they never go out to a third-party search API.
- **Every public port binds to `127.0.0.1`.** Caddy, on the host network, is the only
  ingress. Open WebUI is at `ai.example.com`, SearXNG at `search.example.com`. The
  reasoning is in [`../docs/security.md`](../docs/security.md) (the Docker/UFW gotcha).

## Conventions

- Ports are published as `127.0.0.1:HOST:CONTAINER` unless a service genuinely needs
  to be public.
- Secrets come from the environment (`${VAR}`), never inlined.
- Volumes are bind-mounts relative to the stack folder (`./data`, `./config`).
- Shared networks are declared `external: true` so independent stacks can join them.
