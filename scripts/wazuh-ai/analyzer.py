#!/usr/bin/env python3
"""
Wazuh AI alert triage - webhook receiver.

Wazuh's <integration> posts level-7+ alerts here as JSON. Each alert is sent to
a local LLM (via Ollama) for a 1-10 threat score and a one-line summary. Only
scores above the threshold are pushed to chat, so the channel stays quiet unless
something is worth a look.

Secrets (the chat webhook URL) come from the environment, never hard-coded.
Sanitized for the public repo: the chat webhook is a placeholder.
"""
import json
import os

import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
MODEL = os.getenv("OLLAMA_MODEL", "<LOCAL_MODEL>")
# Required - lives in /etc/wazuh-ai/env (mode 600). Placeholder in the repo.
CHAT_WEBHOOK = os.environ.get("CHAT_WEBHOOK_URL", "<CHAT_WEBHOOK>")
MIN_SCORE = int(os.getenv("MIN_CHAT_SCORE", "7"))

PROMPT = """You are a security analyst reviewing a Wazuh SIEM alert. Analyze it and respond with JSON only.

Alert data:
{alert}

Respond with exactly this JSON:
{{"threat_score": <integer 1-10>, "summary": "<one sentence>", "action": "<what to do>"}}

Scoring guide: 1-6 = informational/low, 7 = watch, 8 = investigate, 9-10 = confirmed attack. Be conservative."""


@app.route("/webhook", methods=["POST"])
def webhook():
    alert = request.get_json(silent=True)
    if not alert:
        return jsonify({"error": "no data"}), 400

    try:
        resp = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "prompt": PROMPT.format(alert=json.dumps(alert, indent=2)),
                "stream": False,
                "format": "json",  # force valid JSON back from the model
            },
            timeout=60,
        )
        analysis = json.loads(resp.json()["response"])
    except Exception as e:
        app.logger.error(f"Ollama error: {e}")
        return jsonify({"error": str(e)}), 500

    score = int(analysis.get("threat_score", 0))
    app.logger.info(f"Alert processed, threat_score={score}")

    if score > MIN_SCORE:
        color = 0xFF0000 if score >= 9 else 0xFF6600
        agent = alert.get("agent", {}).get("name", "unknown")
        level = alert.get("rule", {}).get("level", "?")
        rule = alert.get("rule", {}).get("description", "unknown")

        requests.post(
            CHAT_WEBHOOK,
            json={
                "embeds": [
                    {
                        "title": f"Wazuh Alert - Threat Score {score}/10",
                        "color": color,
                        "fields": [
                            {"name": "Agent", "value": agent, "inline": True},
                            {"name": "Level", "value": str(level), "inline": True},
                            {"name": "Rule", "value": rule, "inline": False},
                            {"name": "Summary", "value": analysis.get("summary", ""), "inline": False},
                            {"name": "Action", "value": analysis.get("action", ""), "inline": False},
                        ],
                    }
                ]
            },
            timeout=10,
        )

    return jsonify({"threat_score": score, "notified": score > MIN_SCORE}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
