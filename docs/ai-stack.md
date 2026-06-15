# AI stack

Local LLMs on the GPU, fronted by a private chat UI with live web search. No
per-token cost and no queries leaving the network. Ollama serves models, Open
WebUI is the front-end, and SearXNG is the web-search backend.

![Open WebUI: the private chat UI over local Ollama models](../assets/open-webui.png)

## Contents

- [Layout](#layout)
- [Models](#models)
- [Custom Modelfiles](#custom-modelfiles)
- [Open WebUI + SearXNG web search](#open-webui--searxng-web-search)
- [Where it is reachable](#where-it-is-reachable)

## Layout

```mermaid
graph LR
    User(("Browser")) -->|ai.example.com| OWUI["Open WebUI"]
    OWUI -->|"OLLAMA_BASE_URL"| Ollama["Ollama (GPU)"]
    OWUI -->|"web search<br/>(ai-stack network)"| SearX["SearXNG"]
    OWUI -->|"render pages"| PW["Playwright"]
```

Ollama runs natively under systemd (direct GPU access). Open WebUI, SearXNG, and
a headless Playwright browser run as Docker Compose stacks.

## Models

Two GPUs, two roles. The home server's RTX 3080 (10 GB) runs the daily models at
moderate context. A second GPU workstation (RTX 5090, 32 GB) runs the same model
families at much larger context (up to 128K) when the VRAM is needed.

**Home server (RTX 3080, 10 GB)** - base models:

| Family | Use |
|--------|-----|
| Gemma | General daily driver, web-search + analysis |
| Qwen (small) | Fast coding, quick tasks |
| Qwen (mid) | Deeper reasoning, complex projects |
| Devstral family | Security / CTF work |

**GPU workstation (RTX 5090, 32 GB)** - the same families at 128K context, for
larger codebases and longer reasoning runs that do not fit on the 3080.

Model selection by task (high level):

| Task | Where |
|------|-------|
| Fast coding | Home server |
| Complex coding / long context | GPU workstation |
| Web search + analysis | Home server |
| Security research | GPU workstation |
| Wazuh alert triage | Home server (Ollama API) |

A small security-focused model on the home server also backs the
[Wazuh AI triage](wazuh.md#ai-triage-pipeline) receiver.

## Custom Modelfiles

The base models ship with modest context windows. For agent use (long files,
multi-step tasks) I build "agent" variants that bump the context with a Modelfile.
The pattern:

```dockerfile
# gemma-agent.modelfile
FROM <base-model>
PARAMETER num_ctx 65536
```

```bash
ollama create gemma-agent -f gemma-agent.modelfile
```

That is the whole trick for most variants - take a base model and raise `num_ctx`
to 32K-64K (home) or 128K (workstation). Models meant for tool-calling also need
a tools-capable chat template; chat-only models are kept for consultation, not
agentic loops.

## Open WebUI + SearXNG web search

Open WebUI is the front-end. It talks to Ollama over `OLLAMA_BASE_URL` and routes
web search to a self-hosted SearXNG, so answers can use live results without
sending the query to any third-party API.

The wiring that matters:

- Open WebUI and SearXNG share a dedicated Docker network (`ai-stack`). Open WebUI
  reaches SearXNG by container name (`http://searxng:8080/search?q=<query>`), not
  over the host or the public domain.
- SearXNG itself is published only on `127.0.0.1:8888` (Caddy serves it publicly
  at `search.example.com`; containers use the internal network name).
- Page content for search results is rendered by a headless Playwright browser on
  the same internal network, so Open WebUI gets readable text rather than raw
  HTML.

Compose sketch (sanitized; see [`../stacks/`](../stacks/) for full files in a
later pass):

```yaml
services:
  open-webui:
    image: ghcr.io/open-webui/open-webui:main
    ports:
      - "127.0.0.1:3000:8080"
    environment:
      - OLLAMA_BASE_URL=http://host.docker.internal:11434
      - RAG_WEB_LOADER_ENGINE=playwright
      - PLAYWRIGHT_WS_URI=ws://playwright:3000
    networks: [internal, ai-stack]
  playwright:
    image: mcr.microsoft.com/playwright:noble
    networks: [internal]

networks:
  internal: {}
  ai-stack:
    external: true
```

SearXNG joins the same external `ai-stack` network so Open WebUI can resolve it
by name.

## Where it is reachable

- `ai.example.com` - Open WebUI (auth on)
- `search.example.com` - SearXNG
- Ollama is internal only (`:11434`), reachable from the laptop and the GPU
  workstation over the tailnet (UFW scopes it to the tailnet CIDR). See
  [`security.md`](security.md).
