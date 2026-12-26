"""Conversation relay: forward turns to the engine, measure latency.

Clean-room behaviour per spec section 4: POST /api/chat carries messages
to the engine's OpenAI-compatible endpoint and returns the reply with
latency statistics. Engine failures surface as ok=false with a reason.
"""

from __future__ import annotations

import os



class ChatService:
    """Pushes conversation turns through the running engine.

    The engine exposes an OpenAI-compatible endpoint; this service only
    forwards messages, records wall-clock latency, and tolerates unknown
    response fields. Tests inject their own fetcher, so no socket is
    needed to exercise the behaviour.
    """

    def __init__(self, app, fetcher=None):
        self.app = app
        self._fetch = fetcher

    def engine_url(self) -> str:
        host = str(self.app.settings.get("host") or "127.0.0.1")
        port = int(self.app.settings.get("port"))
        if host in ("0.0.0.0", ""):
            host = "127.0.0.1"
        return "http://%s:%d/v1/chat/completions" % (host, port)

    def _http_fetch(self, url: str, payload: dict, headers: dict) -> dict:
        import json
        import urllib.request
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=body, method="POST",
                                         headers=dict(headers,
                                                    **{"Content-Type": "application/json"}))
        with urllib.request.urlopen(request, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def complete(self, messages, temperature=None, max_tokens=None) -> dict:
        import time
        if self.app.engine.status()["phase"] != "loaded":
            return {"ok": False,
                    "message": "engine is not loaded; start it first"}
        if not isinstance(messages, list) or not messages:
            return {"ok": False, "message": "messages must be a non-empty list"}
        payload = {"messages": messages}
        model = str(self.app.settings.get("auto_model")
                    or self.app.settings.get("last_model") or "")
        if model:
            payload["model"] = os.path.basename(model)
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        headers = {}
        api_key = str(self.app.settings.get("api_key") or "")
        if api_key:
            headers["Authorization"] = "Bearer %s" % api_key
        fetch = self._fetch or self._http_fetch
        started = time.perf_counter()
        try:
            raw = fetch(self.engine_url(), payload, headers)
        except Exception as exc:
            return {"ok": False, "message": "engine request failed: %s" % exc}
        elapsed = time.perf_counter() - started
        reply = self._extract_reply(raw)
        if reply is None:
            return {"ok": False, "message": "engine returned no choice",
                    "stats": {"latency_seconds": round(elapsed, 4)}}
        stats = {"latency_seconds": round(elapsed, 4),
                 "engine_port": int(self.app.settings.get("port"))}
        stats.update(self._reported_metrics(raw))
        return {"ok": True, "reply": reply, "stats": stats}

    @staticmethod
    def _reported_metrics(raw) -> dict:
        """Forward engine-reported timing and usage figures, when present.

        The console renders first-token latency and decode speed from these;
        an engine that reports none simply omits the fields, and unknown
        shapes are ignored rather than raising.
        """
        if not isinstance(raw, dict):
            return {}
        out = {}
        timings = raw.get("timings")
        if isinstance(timings, dict):
            for name in ("ttft_ms", "decode_tps", "prompt_tps"):
                value = timings.get(name)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    out[name] = round(float(value), 1)
        usage = raw.get("usage")
        if isinstance(usage, dict):
            total = usage.get("total_tokens")
            if isinstance(total, int) and not isinstance(total, bool):
                out["total_tokens"] = total
        return out

    @staticmethod
    def _extract_reply(raw) -> str | None:
        """Pull the first choice's text; unknown fields are ignored."""
        if not isinstance(raw, dict):
            return None
        choices = raw.get("choices")
        if not isinstance(choices, list) or not choices:
            return None
        first = choices[0]
        if not isinstance(first, dict):
            return None
        message = first.get("message")
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            return message["content"]
        text = first.get("text")
        return text if isinstance(text, str) else None