# 0003 - Local Ollama over hosted LLM APIs

## Context

The lab uses LLMs in two places: the private chat assistant (Open WebUI) and the
Wazuh AI triage step that scores high-severity alerts. Both could run against a
hosted API (OpenAI, Anthropic, and so on) or against a local model on the RTX 3080
that is already in the home server.

## Decision

Local inference through Ollama, running natively under systemd for direct GPU
access.

- **Privacy.** Triage prompts contain alert detail - IPs, usernames, log fragments.
  Chat prompts contain whatever I am working on. None of it leaves the host.
- **Zero per-token cost.** The triage pipeline scores every level-7+ alert; a chat
  session can run long. With a local model the marginal cost is electricity, not a
  bill that scales with use.
- **The GPU is already here.** The 3080 (10 GB) handles the daily-driver and coding
  models; a second GPU workstation (RTX 5090, 32 GB) covers the larger long-context
  runs over the tailnet when I need the VRAM.

## Consequences

- Capability ceiling is the local hardware, not a frontier API. For chat and for
  the structured "score 1-10, one-line verdict" triage task this is plenty; both
  are well within what local models do well.
- I run model management myself (pulls, Modelfiles, version drift). Acceptable, and
  part of the point of the lab.
- Ollama binds beyond `localhost` so tailnet peers can reach it, narrowed to the
  tailnet by UFW. Tightening that bind is on the security roadmap.

See [`../ai-stack.md`](../ai-stack.md) and [`../wazuh.md`](../wazuh.md).
