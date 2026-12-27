"""Optional LLM call, for any provider with an OpenAI-compatible API (Groq, Gemini).

Only ``guardrails.generate_feedback`` should use this: it cleans the text that is sent and
checks the text that comes back.
"""

import json
import os
import time
from collections.abc import Callable

import httpx2

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-20b"
TIMEOUT_SECONDS = 5  # for each network step, and for reading the whole reply
MAX_REPLY_BYTES = 200_000

# Takes the system prompt and the user prompt, and returns the raw reply.
LLM = Callable[[str, str], str]


def llm_from_env(transport: httpx2.BaseTransport | None = None) -> LLM | None:
    """Return the configured LLM, or None when ``LLM_API_KEY`` is not set."""
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if api_key in ("", "replace-me"):  # "replace-me" was the placeholder in .env.example
        return None
    base_url = (os.environ.get("LLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    model = os.environ.get("LLM_MODEL") or DEFAULT_MODEL
    if not base_url.startswith("https://"):
        raise ValueError("LLM_BASE_URL must start with https://")

    def call(system: str, user: str) -> str:
        with httpx2.Client(timeout=TIMEOUT_SECONDS, transport=transport) as client:
            deadline = time.monotonic() + TIMEOUT_SECONDS
            with client.stream(
                "POST",
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            ) as response:
                response.raise_for_status()
                # The client's timeout restarts with every chunk, so a reply that trickles in
                # would never hit it. This deadline does not restart.
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    if time.monotonic() > deadline:
                        raise TimeoutError("the reply took too long")
                    if len(body) > MAX_REPLY_BYTES:
                        raise ValueError("the reply is too large")
        return json.loads(body)["choices"][0]["message"]["content"]

    return call
