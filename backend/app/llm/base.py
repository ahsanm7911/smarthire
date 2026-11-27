from dataclasses import dataclass
from typing import Literal, Protocol

ErrorKind = Literal["auth", "quota", "unavailable", "bad_output", "config"]


class LLMError(Exception):
    """Raised for any LLM failure. Messages never include prompts or API keys."""

    def __init__(self, kind: ErrorKind, message: str):
        super().__init__(message)
        self.kind = kind
        self.retry = False  # transient despite its kind (e.g. HTTP 429); the client may try again


@dataclass
class LLMResult:
    text: str
    credits: float = 0.0
    latency_ms: int = 0


Message = dict  # {"role": "system"|"user"|"assistant", "content": str}


class LLMClient(Protocol):
    async def complete(self, messages: list[Message], *, reasoning: Literal["low", "high"] = "low") -> LLMResult: ...
