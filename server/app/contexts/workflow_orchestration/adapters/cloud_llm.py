from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict


class CloudLLMNotConfigured(RuntimeError):
    pass


class DeepSeekClient:
    """Official DeepSeek OpenAI-compatible chat API. Credentials come only from process env."""

    def complete(self, system: str, user: str, *, max_tokens: int = 700, temperature: float = 0.4) -> Dict[str, Any]:
        api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if not api_key:
            raise CloudLLMNotConfigured("DEEPSEEK_API_KEY is not configured in the worker environment")
        base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
        model = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
        timeout = min(90, max(5, int(os.environ.get("DEEPSEEK_TIMEOUT_SECONDS", "45"))))
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature, "max_tokens": max_tokens, "stream": False,
            "response_format": {"type": "json_object"},
        }
        request = urllib.request.Request(
            base + "/chat/completions", data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), method="POST",
            headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise RuntimeError("cloud_llm_response_too_large")
                body = json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Never include request headers or credentials in receipts.
            detail = exc.read(1000).decode("utf-8", errors="replace")
            raise RuntimeError(f"deepseek_http_{exc.code}: {detail[:500]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"deepseek_network_error: {exc.reason}") from exc
        except (TimeoutError, OSError) as exc:
            raise RuntimeError("deepseek_timeout_or_io_error") from exc
        except json.JSONDecodeError as exc:
            raise RuntimeError("deepseek_invalid_envelope_json") from exc
        try:
            content = body["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("empty content")
            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                raise ValueError("content must be a JSON object")
        except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("deepseek_invalid_content_json") from exc
        return {"data": parsed, "model": body.get("model", model), "usage": body.get("usage", {}),
                "provider": "deepseek_official_api", "external_network": True}


deepseek_client = DeepSeekClient()
