"""kie.ai chat client.

POST {base}/{model}/v1/chat/completions, Bearer auth, OpenAI-style body/response.
kie.ai reports most errors as HTTP 200 with {"code": <int>, "msg": "..."}, so `code` is checked too.
"""

import asyncio
import logging
import random
import time
from typing import Literal

import httpx

from app.llm.base import LLMError, LLMResult, Message

logger = logging.getLogger("smarthire.llm")

# Worth another attempt: outages/timeouts, rate limiting (429) and empty replies. Auth, credits (402) and
# config errors are not.
_RETRY_BACKOFF_S = 1.0
_MIN_ATTEMPT_S = 8.0  # don't start an attempt with less time than this left in the budget


def _retryable(e: LLMError) -> bool:
    return e.kind == "unavailable" or getattr(e, "retry", False)


def _kind_for(code: int) -> str:
    if code in (401, 403):
        return "auth"
    if code in (402, 429):
        return "quota"
    if code in (400, 404, 410, 422):
        return "config"
    return "unavailable"


def _error(code: int, message: str) -> LLMError:
    e = LLMError(_kind_for(code), message)
    e.retry = code == 429  # rate limited: back off and try again
    return e


def _empty(message: str) -> LLMError:
    e = LLMError("bad_output", message)
    e.retry = True  # an empty completion is usually a one-off upstream hiccup
    return e


class KieClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.kie.ai",
        timeout: float = 30.0,
        retries: int = 2,
        budget: float | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        """`timeout` caps one attempt; `budget` caps the whole call including retries and backoff, so a
        candidate never waits longer than that for a reply (default: one attempt plus a short retry)."""
        self._key = api_key
        self._url = f"{base_url.rstrip('/')}/{model.strip('/')}/v1/chat/completions"
        self._retries = retries
        self._timeout = timeout
        self._budget = budget if budget is not None else timeout * 2
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def complete(self, messages: list[Message], *, reasoning: Literal["low", "high"] = "low") -> LLMResult:
        body = {"messages": messages, "stream": False, "reasoning_effort": reasoning}
        deadline = time.monotonic() + self._budget
        last: LLMError | None = None
        for attempt in range(self._retries + 1):
            if attempt:
                delay = _RETRY_BACKOFF_S * 2 ** (attempt - 1) * random.uniform(0.75, 1.25)
                if deadline - time.monotonic() - delay < _MIN_ATTEMPT_S:
                    break
                await asyncio.sleep(delay)
            remaining = deadline - time.monotonic()
            try:
                return await self._once(body, timeout=min(self._timeout, remaining))
            except LLMError as e:
                last = e
                if not _retryable(e):
                    raise
                logger.warning("kie.ai call failed (attempt %d): %s", attempt + 1, e)
        assert last is not None
        raise last

    async def _once(self, body: dict, timeout: float) -> LLMResult:
        start = time.perf_counter()
        try:
            r = await self._client.post(
                self._url, json=body, headers={"Authorization": f"Bearer {self._key}"}, timeout=timeout
            )
        except httpx.TimeoutException:
            raise LLMError("unavailable", "kie.ai request timed out") from None
        except httpx.HTTPError as e:
            raise LLMError("unavailable", f"kie.ai connection error: {type(e).__name__}") from None
        latency = int((time.perf_counter() - start) * 1000)

        if r.status_code >= 400:
            raise _error(r.status_code, f"kie.ai HTTP {r.status_code}")
        try:
            data = r.json()
        except ValueError:
            raise LLMError("unavailable", "kie.ai returned a non-JSON response") from None

        code = data.get("code")
        if code is not None and code != 200 and "choices" not in data:
            msg = str(data.get("msg") or "")[:200]
            raise _error(int(code) if str(code).isdigit() else 500, f"kie.ai error {code}: {msg}")
        # Some kie.ai endpoints wrap the payload in "data"
        payload = data.get("data") if isinstance(data.get("data"), dict) and "choices" in data["data"] else data
        try:
            text = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise _empty("kie.ai response had no message content") from None
        if isinstance(text, list):  # content parts
            text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
        if not text or not str(text).strip():
            raise _empty("kie.ai returned an empty message")
        credits = float(payload.get("credits_consumed") or data.get("credits_consumed") or 0)
        return LLMResult(text=str(text), credits=credits, latency_ms=latency)
