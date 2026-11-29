"""Shapes for interview sessions and the JSON the LLM must return."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

InterviewType = Literal["hr", "technical", "behavioural", "mixed"]
Category = Literal["hr", "technical", "behavioural"]
Difficulty = Literal["easy", "medium", "hard"]
Language = Literal["en", "ur"]
LEVELS: tuple[Difficulty, ...] = ("easy", "medium", "hard")

QText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=600)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class InterviewConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: InterviewType = "mixed"
    difficulty_mode: Literal["adaptive", "fixed"] = "adaptive"
    start_difficulty: Difficulty = "medium"
    num_questions: int = Field(default=8, ge=3, le=15)
    language: Language = "en"
    camera: bool = False  # the candidate agreed to facial analysis (webcam metrics, no video stored)


# ----------------------------------------------------------------------------- LLM output contracts


class _Out(BaseModel):
    # Models sometimes add harmless extra keys; ignore them rather than failing.
    model_config = ConfigDict(extra="ignore")


class PlanSlotOut(_Out):
    topic: Short
    anchor: Short | None = None  # the skill / project / experience the question is about
    question: QText


class PlanOut(_Out):
    slots: list[PlanSlotOut] = Field(min_length=1, max_length=15)


class AssessmentOut(_Out):
    quality: int = Field(ge=1, le=5)
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class NextVariants(_Out):
    easier: QText
    same: QText
    harder: QText


class TurnOut(_Out):
    assessment: AssessmentOut
    follow_up: QText | None = None
    next_question: NextVariants | None = None
