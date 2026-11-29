from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.interview.schemas import InterviewConfig
from app.speech import metrics as speech_metrics
from app.vision import metrics as vision_metrics

AnswerText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class InterviewCreate(InterviewConfig):
    pass


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_idx: int
    text: AnswerText | None = None
    skipped: bool = False
    # A spoken answer: the take returned by POST .../speech; `text` is the (reviewed) transcript.
    speech_take_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{24}$")] | None = None

    @model_validator(mode="after")
    def _text_or_skip(self):
        if not self.skipped and not self.text:
            raise ValueError("Provide an answer or skip the question.")
        if self.skipped:
            self.text = None
        return self


class SpeechAnswerOut(BaseModel):
    transcript_raw: str  # what Whisper heard, before the candidate's corrections
    edited: bool
    duration_s: float
    # Speech quality metrics (fluency, fillers, pace, pauses...); shown only after the interview ends.
    metrics: dict | None = None


class AnswerOut(BaseModel):
    text: str | None
    skipped: bool
    response_seconds: int
    mode: Literal["text", "voice"] = "text"
    speech: SpeechAnswerOut | None = None
    # Facial metrics (eye contact, emotions, stress estimate); shown only after the interview ends.
    vision: dict | None = None

    @classmethod
    def from_doc(cls, a: dict | None, finished: bool) -> "AnswerOut | None":
        if a is None:
            return None
        sp = a.get("speech")
        return cls(
            text=a["text"], skipped=a["skipped"], response_seconds=a["response_seconds"], mode=a.get("mode", "text"),
            speech=SpeechAnswerOut(transcript_raw=sp["transcript_raw"], edited=sp["edited"],
                                   duration_s=sp["duration_s"], metrics=sp["metrics"] if finished else None)
            if sp else None,
            vision=a.get("vision") if finished else None,
        )


class SpeechTakeOut(BaseModel):
    take_id: str
    transcript: str
    duration_s: float
    processing_ms: int
    takes_left: int


class AssessmentOut(BaseModel):
    quality: int
    note: str


class QuestionOut(BaseModel):
    idx: int
    text: str
    category: str
    domain: str | None
    difficulty: str
    is_follow_up: bool
    source: Literal["llm", "bank"]
    asked_at: datetime
    answer: AnswerOut | None = None
    # Internal difficulty signal; shown only after the interview ends (real scoring is Module 6).
    assessment: AssessmentOut | None = None


class InterviewSummaryOut(BaseModel):
    id: str
    status: Literal["active", "completed", "abandoned"]
    config: InterviewConfig
    created_at: datetime
    completed_at: datetime | None
    answered: int
    planned: int

    @classmethod
    def from_doc(cls, d: dict) -> "InterviewSummaryOut":
        return cls(
            id=str(d["_id"]), status=d["status"], config=InterviewConfig(**d["config"]),
            created_at=d["created_at"], completed_at=d.get("completed_at"),
            answered=sum(1 for q in d["questions"] if q["answer"] and not q["answer"]["skipped"]),
            planned=len(d["plan"]),
        )


class InterviewOut(InterviewSummaryOut):
    generic: bool
    current_slot: int  # 1-based position in the planned questions
    follow_ups: int
    current_question: QuestionOut | None
    questions: list[QuestionOut]
    ai_generated: bool  # False when the session ran entirely on the question bank
    speech_summary: dict | None = None  # voice answers only, after the interview ends (input to Module 6)
    vision_summary: dict | None = None  # webcam metrics, after the interview ends (input to Module 6)

    @classmethod
    def from_doc(cls, d: dict) -> "InterviewOut":
        base = InterviewSummaryOut.from_doc(d).model_dump()
        finished = d["status"] != "active"
        qs = []
        for q in d["questions"]:
            item = QuestionOut(**{k: q.get(k) for k in QuestionOut.model_fields if k not in ("answer", "assessment")},
                               answer=AnswerOut.from_doc(q["answer"], finished),
                               assessment=q.get("assessment") if finished else None)
            qs.append(item)
        current = qs[-1] if not finished and qs and qs[-1].answer is None else None
        return cls(
            **base,
            generic=d.get("generic", False),
            current_slot=d["slot_cursor"] + 1,
            follow_ups=d.get("follow_ups", 0),
            current_question=current,
            questions=qs,
            ai_generated=any(q["source"] == "llm" for q in d["questions"]),
            speech_summary=speech_metrics.summarise(d["questions"]) if finished else None,
            vision_summary=vision_metrics.summarise(d["questions"]) if finished else None,
        )


class VisionWindowIn(BaseModel):
    """~2 s of webcam tracking for the current question (computed in the browser with MediaPipe)."""

    model_config = ConfigDict(extra="forbid")

    duration_s: float = Field(gt=0.2, le=10)
    frames: int = Field(ge=0, le=600)
    face_frames: int = Field(ge=0, le=600)
    eye_contact_frames: int = Field(ge=0, le=600)
    blinks: int = Field(ge=0, le=60)
    head_motion: float | None = Field(default=None, ge=0, le=1000)  # degrees per second
    tension: float | None = Field(default=None, ge=0, le=1)  # brow lowering + lip pressing, 0–1
    crops: list[Annotated[str, StringConstraints(max_length=80_000)]] = Field(default_factory=list, max_length=8)
