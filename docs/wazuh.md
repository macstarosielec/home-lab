# Wazuh: SIEM, agents, and AI triage

Self-hosted Wazuh is the security backbone of the lab. The manager and dashboard
run at home, agents run on every host (home and both cloud VPS), and custom
detection rules sit on top of the defaults. The piece I am most proud of is the
last step: high-severity alerts are scored by a local LLM before anything reaches
my chat, so I get a one-line verdict instead of raw alert JSON.

See also [`security.md`](security.md) for host hardening, and the sanitized
triage setup in [`../scripts/wazuh-ai/`](../scripts/wazuh-ai/).

## Contents

- [Topology](#topology)
- [Manager and dashboard](#manager-and-dashboard)
- [Agents and what each host ships](#agents-and-what-each-host-ships)
- [Custom detection rules](#custom-detection-rules)
- [The Supabase auth-audit example](#the-supabase-auth-audit-example)
- [AI triage pipeline](#ai-triage-pipeline)
- [Roadmap](#roadmap)

## Topology

The manager runs in Docker on the home server. Agents on the cloud VPS reach it
over the tailnet (ports `1514`/`1515`), never the public internet. The dashboard
sits behind Caddy at `wazuh.example.com`.

```mermaid
graph TB
    subgraph home["Home server"]
        Mgr["Wazuh manager<br/>(Docker)"]
        Dash["Wazuh dashboard<br/>wazuh.example.com"]
        AgentH["Agent (home)"]
        Mgr --> Dash
        AgentH -->|local| Mgr
    end

    subgraph cloud["Cloud VPS"]
        AgentP["Agent (production VPS)"]
        AgentT["Agent (tooling VPS)"]
    end

    AgentP -->|"1514/1515 over tailnet"| Mgr
    AgentT -->|"1514/1515 over tailnet"| Mgr
```

## Manager and dashboard

![Wazuh dashboard: agents summary and the last-24h alert severity breakdown](../assets/wazuh-dashboard.png)

- The manager runs as a Docker stack on the home server. Because it
  is containerized, config edits and restarts go through Docker, not `systemctl`:
  copy the file out, edit, copy it back, `docker restart` the manager container.
- The dashboard (port `5601`, self-signed) is fronted by Caddy with
  `tls_insecure_skip_verify` on the upstream, so the browser gets a valid public
  cert while the internal hop stays self-signed. See [`../caddy/`](../caddy/).
- Custom decoders and rules live in `/var/ossec/etc/decoders/local_decoder.xml`
  and `/var/ossec/etc/rules/local_rules.xml` inside the manager container.

UFW on the home server allows `1514`/`1515` only from the tailnet CIDR
(`100.64.0.0/10`). The Docker-publishes-past-UFW caveat applies here and is
covered in [`security.md`](security.md).

## Agents and what each host ships

| Host | Ships |
|------|-------|
| Home server | Standard syscheck/rootcheck, system logs, auth |
| Production VPS | System and SSH logs, plus an app auth-audit trail (below) |
| Tooling VPS | System and SSH logs, CI runner host activity |

The production VPS is the interesting one. One FastAPI service uses JWT / Supabase
auth, and it writes an append-only JSONL audit trail to `/var/log/aethar/auth.jsonl`.
The Wazuh agent tails that file as a JSON `localfile`:

```xml
<localfile>
  <log_format>json</log_format>
  <location>/var/log/aethar/auth.jsonl</location>
</localfile>
```

With `log_format=json`, Wazuh parses every JSON key into `data.<field>`
automatically, so rules match on fields with no regex extractors. The only
decoders needed are tiny `prematch` anchors:

```xml
<decoder name="aethar-auth">
  <prematch>"event_type":"jwt_</prematch>
</decoder>
```

A second source on the same file comes from a poller (`cron`, every 5 min) that
reads Supabase's `auth.audit_log_entries` table and appends normalized events to
the same JSONL. So the agent ships two event families from one file: in-app JWT
verification results and Supabase-side auth audit events.

## Custom detection rules

Two rule groups sit on top of the Wazuh defaults. Both follow the same shape:
a level-0 base rule matches the decoded event, single events get low
informational levels, and frequency-based aggregations catch attack patterns.

**JWT verification (`100100`-`100123`).** From the in-app middleware audit trail.

| Rule | Level | What it catches |
|------|-------|-----------------|
| `100110` | 3 | JWT auth success (dashboards) |
| `100111`/`100112` | 4 | Single failure / missing bearer token |
| `100120` | 10 | Brute force: 10 failures in 5 min from one IP |
| `100121` | 9 | Expired-token spike (app bug or probing) |
| `100122` | 12 | Success after brute force - attack likely succeeded |
| `100123` | 11 | Invalid signature - never a user typo |

The brute-force chain is the useful part. `100120` fires on 10 failures from the
same IP, and `100122` then watches for a *success* from an IP that already
tripped `100120` - the "they finally got in" signal, tagged MITRE `T1110.004`:

```xml
<rule id="100120" level="10" frequency="10" timeframe="300">
  <if_matched_sid>100111</if_matched_sid>
  <same_field>ip</same_field>
  <description>Possible JWT brute-force: 10 failures in 5min from $(ip)</description>
  <mitre><id>T1110.001</id></mitre>
  <group>authentication_failures,attack,</group>
</rule>
```

## The Supabase auth-audit example

The second group (`100200`-`100222`) is the worked example. Supabase emits an
auth audit log; the poller normalizes each entry to a `supabase_audit` event with
a `supabase_action` field, and rules classify by action.

Single events get low levels (login `3`, signup `4`, password recovery `5`,
user deleted `6`). The value is in the three aggregations on top:

| Rule | Level | Pattern | MITRE |
|------|-------|---------|-------|
| `100220` | 10 | Signup flood: 5 signups in 5 min from one IP | `T1136` |
| `100221` | 10 | Recovery flood: 5 resets in 5 min from one IP - possible takeover | `T1110.002` |
| `100222` | 12 | Bulk delete: 5 deletions in 60s - possible data destruction | `T1485` |

```xml
<rule id="100221" level="10" frequency="5" timeframe="300">
  <if_matched_sid>100205</if_matched_sid>
  <same_field>ip_address</same_field>
  <description>Supabase Auth: password recovery flood - 5 requests in 5min from $(ip_address) - possible account takeover</description>
  <mitre><id>T1110.002</id></mitre>
  <group>attack,</group>
</rule>
```

One design note baked into `100222`: service-role deletions have no source IP,
so the bulk-delete rule deliberately drops the `same_field` IP correlation and
keys on rate alone.

Validate rule changes before restarting the manager:

```bash
echo '{"event_type":"supabase_audit","supabase_action":"user_signedup","actor_username":"service_role","ip_address":"<IP>","product":"supabase-auth"}' \
  | docker exec -i <wazuh-manager-container> /var/ossec/bin/wazuh-logtest
# expect: rule 100204, level 4
```

## AI triage pipeline

Custom rules cut the noise, but a level-7+ alert still arrives as a wall of JSON.
The triage step turns it into a scored, one-line verdict. Wazuh's `<integration>`
fires on any alert at level 7 or above, posts it to a small local webhook
receiver, the receiver asks a local LLM (via Ollama) to score it `1-10`, and only
scores above 7 are pushed to chat.

```mermaid
graph LR
    Mgr["Wazuh manager<br/>(level &gt;= 7)"] -->|"&lt;integration&gt; webhook POST"| RX["analyzer.py<br/>webhook receiver"]
    RX -->|"/api/generate"| Ollama["Ollama (local LLM)<br/>scores threat 1-10"]
    Ollama -->|"score &gt; 7"| Chat["Chat alert<br/>(severity-colored)"]
    Ollama -->|"score &lt;= 7"| Drop["logged, no alert"]
```

Wiring, end to end:

1. **`<integration>` block** in the manager's `ossec.conf` posts level-7+ alerts
   as JSON to the receiver. Wazuh also requires a physical bridge script in
   `/var/ossec/integrations/` named to match `<name>` - the `hook_url` alone is
   not enough.
2. **The receiver** (`analyzer.py`, a small Flask app) formats the alert into a
   prompt and calls Ollama with `format: json` and a low temperature for a stable,
   parseable verdict.
3. **The model** returns `{threat_score, summary, action}`. The receiver posts to
   chat only when `threat_score > 7`, color-coded by severity.

Two environment details that cost time and are worth recording:

- The manager runs in Docker, so it cannot reach the host as `localhost` or
  `host.docker.internal` (the latter does not resolve in this image). The webhook
  URL targets the Docker network gateway instead (`http://<DOCKER_GW_IP>:5000/webhook`),
  which routes to the receiver listening on the host.
- The chat webhook secret lives in an `EnvironmentFile` (`/etc/wazuh-ai/env`,
  mode `600`), never in the script or the unit.

The full sanitized setup - receiver, systemd unit, the `<integration>` snippet,
the bridge script, and wiring instructions - is in
[`../scripts/wazuh-ai/`](../scripts/wazuh-ai/).

## Roadmap

Level 1 (above) is live. Planned next:

- **Level 2 - streaming correlation.** Feed Wazuh events through a Redis/Valkey
  queue into a Python consumer with a 5-minute window and a larger-context model,
  to correlate across hosts (home + cloud) without per-rule thresholds.
- **FIM** on the production app directory, alerting on changes outside a deploy
  window.
- **MITRE ATT&CK dashboards** and selective **Active Response** (for example, an
  automated firewall ban on a confirmed brute force).
