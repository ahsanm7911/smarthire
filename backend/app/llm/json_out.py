"""Getting validated JSON out of a model that has no JSON mode."""

import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.llm.base import LLMClient, LLMError, LLMResult, Message

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)


def extract_json(text: str) -> object:
    """Parse the first JSON object/array in text, tolerating ``` fences and surrounding prose."""
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for cand in candidates:
        cand = cand.strip()
        try:
            return json.loads(cand)
        except ValueError:
            pass
        start = min((i for i in (cand.find("{"), cand.find("[")) if i >= 0), default=-1)
        if start < 0:
            continue
        try:
            obj, _ = json.JSONDecoder().raw_decode(cand[start:])
            return obj
        except ValueError:
            continue
    raise ValueError("no JSON found")


def _problem(text: str, model: type[T]) -> tuple[T | None, str | None]:
    try:
        return model.model_validate(extract_json(text)), None
    except ValueError as e:  # includes ValidationError
        if isinstance(e, ValidationError):
            errs = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5])
            return None, f"JSON did not match the schema ({errs})"
        return None, "the reply was not valid JSON"


async def complete_json(
    llm: LLMClient, messages: list[Message], model: type[T], *, check=None
) -> tuple[T, list[LLMResult]]:
    """Call the LLM and validate the reply as `model`; one repair round-trip on failure.

    `check(obj) -> str | None` can add semantic checks (e.g. language); a returned string is the problem.
    """
    results: list[LLMResult] = []
    convo = list(messages)
    for attempt in range(2):
        res = await llm.complete(convo)
        results.append(res)
        obj, problem = _problem(res.text, model)
        if obj is not None and check is not None:
            problem = check(obj)
        if problem is None and obj is not None:
            return obj, results
        if attempt == 0:
            convo += [
                {"role": "assistant", "content": res.text[:6000]},
                {"role": "user", "content": f"That reply is unusable: {problem}. Reply again with ONLY the corrected "
                                            "JSON object, no prose and no code fences."},
            ]
    raise LLMError("bad_output", f"model output unusable after repair: {problem}")
