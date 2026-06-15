# Wazuh AI triage

A small webhook receiver that scores Wazuh alerts with a local LLM and pushes
only the high-confidence ones to chat. This is the centerpiece of the SIEM
setup; the full write-up is in [`../../docs/wazuh.md`](../../docs/wazuh.md).

Everything here is sanitized: IPs, the model name, the service user, and the
chat webhook are placeholders. No secrets.

## Flow

```
Wazuh manager (level >= 7)
  -> <integration> -> bridge script (custom-ai) -> POST /webhook
analyzer.py (Flask, host :5000)
  -> Ollama /api/generate  (threat_score 1-10, summary, action)
  -> chat webhook  (only if score > MIN_CHAT_SCORE)
```

## Files

| File | Where it goes | Purpose |
|------|---------------|---------|
| `analyzer.py` | `/opt/wazuh-ai/analyzer.py` | Webhook receiver + LLM call |
| `wazuh-ai.service` | `/etc/systemd/system/` | Runs the receiver, loads the env file |
| `env.example` | copy to `/etc/wazuh-ai/env` | Secrets and config (mode `600`) |
| `ossec-integration.xml` | into the manager's `ossec.conf` | Fires the webhook on level-7+ alerts |
| `custom-ai` | `/var/ossec/integrations/` (in the manager container) | Bridge script Wazuh actually executes |

## Wiring

1. **Receiver.** Put `analyzer.py` in `/opt/wazuh-ai/`, create a venv, and
   install deps:

   ```bash
   python3 -m venv /opt/wazuh-ai/venv
   /opt/wazuh-ai/venv/bin/pip install flask requests
   ```

2. **Secrets.** Copy `env.example` to `/etc/wazuh-ai/env`, fill in the real chat
   webhook and model name, then lock it down:

   ```bash
   sudo chmod 600 /etc/wazuh-ai/env
   sudo chown root:root /etc/wazuh-ai/env
   ```

3. **Service.** Install the unit, set `User=` to your service account, enable it:

   ```bash
   sudo cp wazuh-ai.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now wazuh-ai
   ```

4. **Wazuh integration.** Add the `ossec-integration.xml` block to the manager's
   `ossec.conf`, and install the `custom-ai` bridge script:

   ```bash
   docker cp custom-ai <wazuh-manager-container>:/var/ossec/integrations/custom-ai
   docker exec <wazuh-manager-container> chmod 750 /var/ossec/integrations/custom-ai
   docker exec <wazuh-manager-container> chown root:wazuh /var/ossec/integrations/custom-ai
   docker restart <wazuh-manager-container>
   ```

   Set `<hook_url>` to the Docker network gateway (`http://<DOCKER_GW_IP>:5000/webhook`),
   not `localhost` or `host.docker.internal` - neither reaches the host from
   inside the manager container.

## Test

Bypass Wazuh and POST a synthetic alert straight to the receiver:

```bash
curl -s -X POST http://localhost:5000/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "rule":  {"id": "5712", "level": 10, "description": "sshd: brute force trying to get access to the system"},
    "agent": {"name": "<HOST>"},
    "data":  {"srcip": "<IP>"}
  }'
```

Watch the logs with `journalctl -fu wazuh-ai`. Expect a JSON response with a
`threat_score`, and a chat alert if the score clears the threshold.

## Notes

- `format: json` on the Ollama call forces a parseable response; temperature is
  kept low for stable scoring.
- The receiver double-checks the level, but Wazuh's `<level>7</level>` already
  filters most noise upstream.
- Roadmap (streaming correlation, FIM, Active Response) is in the
  [Wazuh doc](../../docs/wazuh.md#roadmap).
