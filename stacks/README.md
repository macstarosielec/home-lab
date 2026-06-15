# stacks/

Sanitized Docker Compose stacks that run on the home server (and, where relevant, the cloud
VPS) will live here in **Phase 2** - one folder per stack (e.g. `open-webui/`, `searxng/`,
`caddy/`, `wazuh/`).

Every file published here is scrubbed: no `.env` values, secrets, tokens, or real
IPs/hostnames - placeholders only. The real stacks live under `~/docker/` on the host.
