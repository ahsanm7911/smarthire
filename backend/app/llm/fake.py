"""Offline stand-in for the LLM: deterministic, schema-valid replies built from the prompt's <request> block.

Used by the test suite and with LLM_PROVIDER=fake for development without a kie.ai key.
"""

import json
import re
from typing import Literal

from app.llm.base import LLMError, LLMResult, Message

_TAG = r"<{0}>\n(.*?)\n</{0}>"

_EN = {
    "hr": "Tell me about yourself and what draws you to a career in {x}.",
    "technical": "Can you walk me through how you used {x} and the main technical decision you made with it?",
    "behavioural": "Describe a time you had to deliver work involving {x} under a tight deadline. What did you do?",
}
_UR = {
    "hr": "اپنے بارے میں بتائیں اور آپ {x} میں کیریئر کیوں بنانا چاہتے ہیں؟",
    "technical": "آپ نے {x} کو کیسے استعمال کیا اور اس میں سب سے اہم تکنیکی فیصلہ کیا تھا؟",
    "behavioural": "کوئی ایسا وقت بتائیں جب آپ کو {x} سے متعلق کام کم وقت میں مکمل کرنا پڑا۔ آپ نے کیا کیا؟",
}
_LEVEL_EN = {"easier": " Keep it simple.", "same": "", "harder": " What trade-offs and edge cases did you consider?"}
_LEVEL_UR = {"easier": " مختصر بتائیں۔", "same": "", "harder": " آپ نے کن trade-offs اور مشکلات پر غور کیا؟"}


def _section(text: str, tag: str):
    m = re.findall(_TAG.format(tag), text, re.S)
    if not m:
        return None
    raw = m[-1].replace(f"<\\/{tag}>", f"</{tag}>")
    try:
        return json.loads(raw)
    except ValueError:
        return raw


class FakeLLM:
    def __init__(self, fail: bool = False, garbage: bool = False):
        self.fail = fail
        self.garbage = garbage
        self.calls = 0

    async def complete(self, messages: list[Message], *, reasoning: Literal["low", "high"] = "low") -> LLMResult:
        self.calls += 1
        if self.fail:
            raise LLMError("unavailable", "fake LLM is configured to fail")
        if self.garbage:
            return LLMResult(text="Sorry, I cannot help with that.", credits=0.0)
        prompt = next(m["content"] for m in reversed(messages) if m["role"] == "user" and "<request>" in m["content"])
        req = _section(prompt, "request")
        brief = _section(prompt, "candidate_profile") or {}
        lang = req.get("language", "en")
        tpl, lvl = (_UR, _LEVEL_UR) if lang == "ur" else (_EN, _LEVEL_EN)
        topics = (brief.get("skills_used_in_work") or []) + [p["name"] for p in brief.get("projects") or []]
        topics = topics or brief.get("domains") or ["software development"]

        if req["task"] == "plan":
            slots = []
            for i, slot in enumerate(req["slots"]):
                x = slot.get("domain") if slot["category"] == "hr" and slot.get("domain") else topics[i % len(topics)]
                slots.append({"topic": f"{slot['category']} {i + 1}", "anchor": x,
                              "question": f"{tpl[slot['category']].format(x=x)} ({i + 1})"})
            return LLMResult(text=json.dumps({"slots": slots}, ensure_ascii=False), credits=0.01)

        answer = _section(prompt, "answer") or ""
        n = len(str(answer))
        quality = 2 if n < 40 else 5 if n > 200 else 3
        out: dict = {"assessment": {"quality": quality, "note": f"answer length {n}"}}
        out["follow_up"] = (
            ("Could you give a concrete example with specific details?" if lang == "en"
             else "کیا آپ کوئی واضح مثال تفصیل کے ساتھ دے سکتے ہیں؟")
            if req.get("follow_up_allowed") and quality == 2 else None
        )
        nxt = req.get("next_slot")
        if nxt:
            base = nxt.get("planned_question") or tpl[nxt["category"]].format(x=topics[0])
            out["next_question"] = {k: base + v for k, v in lvl.items()}
        else:
            out["next_question"] = None
        # wrap in a code fence like real models often do
        return LLMResult(text="```json\n" + json.dumps(out, ensure_ascii=False) + "\n```", credits=0.01)
