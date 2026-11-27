import logging

from app.core.config import get_settings
from app.llm.base import LLMClient, LLMError, LLMResult

__all__ = ["LLMClient", "LLMError", "LLMResult", "get_llm", "set_llm", "llm_status"]

logger = logging.getLogger("smarthire.llm")

_client: LLMClient | None = None
_initialised = False


def get_llm() -> LLMClient | None:
    """The configured LLM, or None when none is available (interviews then use the question bank)."""
    global _client, _initialised
    if not _initialised:
        s = get_settings()
        if s.llm_provider == "fake":
            from app.llm.fake import FakeLLM

            _client = FakeLLM()
        elif s.kie_api_key and s.kie_api_key.get_secret_value().strip():
            from app.llm.kie import KieClient

            _client = KieClient(
                s.kie_api_key.get_secret_value().strip(), s.kie_model, s.kie_base_url,
                timeout=s.llm_timeout_s, retries=s.llm_retries, budget=s.llm_budget_s,
            )
        else:
            logger.warning("KIE_API_KEY is not set: interviews will use the built-in question bank only.")
            _client = None
        _initialised = True
    return _client


def set_llm(client: LLMClient | None) -> None:
    """Override the LLM (tests)."""
    global _client, _initialised
    _client, _initialised = client, True


def llm_status() -> str:
    s = get_settings()
    c = get_llm()
    return "fake" if s.llm_provider == "fake" else ("kie:" + s.kie_model if c else "none (question bank only)")
