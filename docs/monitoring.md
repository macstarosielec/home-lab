# Monitoring

Monitoring in the lab splits cleanly in two: **availability** and **security**.
Uptime Kuma answers "is it up and responding?"; Wazuh answers "is something wrong
or hostile?". They are separate tools on purpose, with no overlap to maintain.

## Contents

- [The split: availability vs security](#the-split-availability-vs-security)
- [Uptime Kuma status page](#uptime-kuma-status-page)
- [What it checks](#what-it-checks)
- [Security monitoring](#security-monitoring)

## The split: availability vs security

| Question | Tool | Where |
|----------|------|-------|
| Is the service up and responding correctly? | Uptime Kuma | Tooling VPS |
| Is something compromised, probing, or hardening-broken? | Wazuh SIEM | Manager at home, agents everywhere |

Keeping these apart means each does one job well. Uptime Kuma is a black-box prober:
it does not care why a service is down, only that it is. Wazuh is the white-box
detector: it reads logs, file integrity, and auth events from inside each host. The
full security write-up is in [`wazuh.md`](wazuh.md) and [`security.md`](security.md);
this doc does not repeat it.

## Uptime Kuma status page

Uptime Kuma runs on the tooling VPS, behind that host's Caddy, and publishes a
public status page at `status.example.com`. It is deliberately off the production
VPS: if production has a bad day, the thing reporting on it should not be on the same
box. The tooling VPS already hosts the CI runner and the log receiver, so the status
page lives with the rest of the out-of-band tooling.

State is a SQLite database in the container's volume - small, easy to back up, no
external dependency for a tool whose whole job is to keep working when other things
do not.

## What it checks

The monitors are organized per API, with variants so a single service is watched
from more than one angle:

- **Per-service HTTP checks** - one monitor per production API (salary, cost,
  skills, e-invoice, eurostat, portal) plus their public web pages.
- **Smoke variants** - a deeper check that exercises a real endpoint, not just a
  `200` on `/health`, so a service that is "up" but returning errors still trips.
- **Staging variants** - the same checks against the staging stack, so a regression
  shows up before it reaches production.

A monitor failing flips the public status page and fires a notification. The point
is the same as the rest of the lab's posture: find out from a probe, not from a user.

## Security monitoring

Everything threat-shaped - intrusion attempts, brute force, file changes, auth
anomalies - is Wazuh's job, not Uptime Kuma's. The manager runs at home, agents run
on every host (home and both cloud VPS), and high-severity alerts are scored by a
local LLM before they reach chat. That pipeline, the custom detection rules, and the
agent topology are all in [`wazuh.md`](wazuh.md). Host hardening that sits underneath
it is in [`security.md`](security.md).
