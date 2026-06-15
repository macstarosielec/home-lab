# Security

Host hardening across the fleet: the home server and both cloud VPS. The goal is
a small attack surface and no public admin plane. Detection sits on top of this
and is documented separately in [`wazuh.md`](wazuh.md).

## Contents

- [Principles](#principles)
- [SSH over Tailscale only](#ssh-over-tailscale-only)
- [Firewall (UFW)](#firewall-ufw)
- [The Docker-bypasses-UFW gotcha](#the-docker-bypasses-ufw-gotcha)
- [When hardening bit back: container to host](#when-hardening-bit-back-container-to-host)
- [fail2ban](#fail2ban)
- [Patching and vulnerability management](#patching-and-vulnerability-management)
- [What this bought](#what-this-bought)

## Principles

- Keep the blast radius small. Personal data stays at home; only public APIs run
  in the cloud.
- No public admin surface. SSH and inter-host admin traffic ride the tailnet.
- Defense in depth: even where one control already covers a port, a second layer
  goes in (firewall plus fail2ban, UFW rules even where Docker may bypass them).

## SSH over Tailscale only

Every host accepts SSH only from the Tailscale CIDR (`100.64.0.0/10`). Public
port `22` is closed to the internet. This is the single biggest reduction in
attack surface: SSH brute-force bots cannot reach `sshd` at all, because UFW
drops them before the daemon sees the packet.

Other sshd hardening applied across hosts:

- Key auth only - `PasswordAuthentication no`. (One cloud host had been left on
  `PasswordAuthentication yes`; that was caught and fixed during the audit.)
- Root login restricted to key-based (`prohibit-password`) where direct root is
  needed for tooling, disabled otherwise.

## Firewall (UFW)

UFW is enabled on every host with an explicit allowlist. Public exposure is HTTPS
only; everything administrative is tailnet-scoped.

**Cloud VPS** (production and tooling):

```
80/tcp   ALLOW   Anywhere          # Caddy HTTP -> HTTPS redirect / ACME
443/tcp  ALLOW   Anywhere          # Caddy HTTPS
22       ALLOW   100.64.0.0/10     # SSH, tailnet only
```

**Home server:**

```
22       ALLOW   100.64.0.0/10     # SSH, tailnet only
80/tcp   ALLOW   Anywhere          # Caddy HTTP redirect
443/tcp  ALLOW   Anywhere          # Caddy HTTPS
1514     ALLOW   100.64.0.0/10     # Wazuh agents (cloud, over tailnet)
1515     ALLOW   100.64.0.0/10     # Wazuh agent enrollment
11434    ALLOW   100.64.0.0/10     # Ollama (laptop / workstation, over tailnet)
```

Ollama listens on `0.0.0.0:11434` at the process level so tailnet peers can reach
it, but UFW narrows that to the tailnet CIDR. Tightening the bind itself to
`127.0.0.1` and reaching it only through a tailnet reverse proxy is on the list.

## The Docker-bypasses-UFW gotcha

This one is worth calling out because it is a common, silent foot-gun. When a
container publishes a port (`-p` / `ports:`), Docker writes its own `iptables`
rules ahead of UFW's chain. The result: a published container port can be
reachable from the network **even if UFW says it is blocked**. UFW is not
actually in the path for that traffic.

How it is handled here:

- **Bind published ports to `localhost`.** Every app port that does not need to
  be public is published as `127.0.0.1:HOST:CONTAINER` (for example Open WebUI on
  `127.0.0.1:3000`, SearXNG on `127.0.0.1:8888`). Caddy, on the host network, is
  the only thing that proxies to them. A `localhost` bind is not exposed past the
  host regardless of the UFW/Docker interaction.
- **Keep the UFW rules anyway.** The Wazuh agent ports (`1514`/`1515`) are kept
  in the allowlist for consistency and as a guard for future changes, even though
  Docker may bypass UFW for them. The real containment for those is the tailnet
  plus the localhost-bind discipline above.
- The proper fix for ports that must be published on a routable interface is a
  `DOCKER-USER` iptables chain; that is a planned refinement rather than a
  current dependency, because nothing sensitive is published beyond `localhost`.

## When hardening bit back: container to host

Locking `11434` to the tailnet CIDR had a side effect I had to debug later: a container could no longer reach Ollama on the host.

- **Symptom.** Open WebUI showed zero models. The Ollama service was healthy with models loaded, and Open WebUI pointed at `host.docker.internal:11434`, so the config looked correct.
- **Cause.** Open WebUI runs on a custom Docker bridge network, not the default one. When it dialed `host.docker.internal` (the host gateway), the source address was that custom Docker subnet (a `172.x` range), which was not in the UFW allowlist for `11434` - only the tailnet CIDR was. UFW dropped it, so the connection timed out. A timeout, not a refusal, is the tell for a firewall drop rather than a closed port.
- **Fix.** Allow the Docker bridge range to reach the port, alongside the tailnet:

```
ufw allow from 172.16.0.0/12 to any port 11434 proto tcp   # docker bridges -> Ollama
```

`172.16.0.0/12` covers every Docker bridge subnet, so it survives new networks being created, and it does not widen public exposure - only on-host containers sit in that range.

Lesson: tailnet-scoping a host service is good hardening, but anything reached from inside Docker arrives from a Docker subnet, not the tailnet, so the allowlist has to cover both. The cleaner long-term answer is to put Ollama and its consumers on a shared Docker network, or bind Ollama to the bridge and skip the host-gateway hop.

## fail2ban

fail2ban runs on every host as a second layer behind UFW: `maxretry 3`, 24-hour
ban. With public SSH already closed, its main value is on the tailnet side and on
any service that does reach the public internet, catching repeated failures that
slip past the firewall posture.

## Patching and vulnerability management

- `apt upgrade` plus broken-package cleanup applied across all hosts during the
  hardening pass.
- A kernel/package cleanup removed stale kernels and pulled the Wazuh-reported CVE
  count down by roughly half on the production VPS. The remainder are open CVEs in
  the current kernel and in packages with no upstream patch yet (for example QEMU,
  libc) - nothing actionable beyond tracking Ubuntu Security updates.
- Wazuh's vulnerability detector gives the running CVE inventory per agent, which
  is what flags when a cleanup or upgrade is worth doing.

## What this bought

- SSH brute-force bots can no longer reach `sshd` on any host; the public `:22`
  surface is gone.
- fail2ban is a real second layer for the remaining (tailnet) SSH path.
- Ollama is not exposed to the LAN or the internet - tailnet-scoped only.
- A clean, known firewall posture per host, with the Docker/UFW interaction
  understood and contained rather than assumed away.

Future items: `sysctl` kernel hardening (`tcp_syncookies`, `dmesg_restrict`,
etc.), the `DOCKER-USER` chain, and the Ollama `127.0.0.1` bind. Detection and
response live in [`wazuh.md`](wazuh.md).
