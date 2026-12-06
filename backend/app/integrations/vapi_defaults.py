"""Defaults for a NEW Tara assistant (Option A). Existing assistants (Option B) are never given these settings.

All AI configuration lives in Vapi: the model below is Vapi-hosted and billed to the Vapi account; Tara's backend holds no
AI-provider key. After creation, the administrator changes model, voice and prompt in the Vapi dashboard; Sync never
overwrites them.
"""

from __future__ import annotations

from typing import Any

from app.prompts import PRIMARY_PROMPT

ASSISTANT_NAME = "Tara - Adamas Admission Counsellor"
MODEL = {"provider": "openai", "model": "gpt-4.1-mini", "temperature": 0.3}   # Vapi-hosted model: no OpenAI key on Tara's side
VOICE = {"provider": "cartesia", "model": "sonic-3.5", "voiceId": "f91ab3e6-5071-4e15-b016-cde6f2bcd222"}
TRANSCRIBER = {"provider": "soniox", "model": "stt-rt-v6", "languages": []}   # automatic multilingual detection and code-switching
FIRST_MESSAGE = ("Hello! I'm Tara, the AI admission counsellor for Adamas University. I can help you find the right programme, "
                 "check eligibility, fees and scholarships, and plan your next steps. Are you a student or a parent?")
SERVER_MESSAGES = ["end-of-call-report", "status-update", "transcript", "tool-calls"]


def assistant_payload(tool_ids: list[str], server_url: str, secret: str | None) -> dict[str, Any]:
    server: dict[str, Any] = {"url": server_url.rstrip("/") + "/api/vapi/events"}
    if secret:
        server["headers"] = {"x-vapi-secret": secret}
    return {
        "name": ASSISTANT_NAME,
        "model": {**MODEL, "messages": [{"role": "system", "content": PRIMARY_PROMPT}], "toolIds": tool_ids, "tools": []},
        "voice": dict(VOICE), "transcriber": dict(TRANSCRIBER),
        "firstMessageMode": "assistant-speaks-first", "firstMessage": FIRST_MESSAGE,
        "server": server, "serverMessages": list(SERVER_MESSAGES), "maxDurationSeconds": 900,
        "backgroundSpeechDenoisingPlan": {"smartDenoisingPlan": {"enabled": True}},
        "startSpeakingPlan": {"waitSeconds": 0.4}, "stopSpeakingPlan": {"numWords": 2},
        "analysisPlan": {"summaryPlan": {"enabled": True}},
        # Students may talk about how they feel. Tara can erase its own wellbeing records on request, but not Vapi's, so new
        # Tara assistants don't record call audio (Vapi's default is to record). Transcripts follow the Vapi account's
        # retention settings; see docs/PSYCHOLOGICAL_SAFETY.md.
        "artifactPlan": {"recordingEnabled": False},
    }
