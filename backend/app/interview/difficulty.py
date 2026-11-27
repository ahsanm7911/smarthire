"""Deterministic difficulty controller.

Levels: 0 = easy, 1 = medium, 2 = hard. In adaptive mode two strong answers in a row (quality ≥ 4) move
up a level, and any weak answer (quality ≤ 2, or a skipped question) moves down. Fixed mode never changes.
"""

from dataclasses import dataclass

from app.interview.schemas import LEVELS, Difficulty


@dataclass
class DifficultyState:
    level: int = 1
    streak: int = 0
    adaptive: bool = True

    @classmethod
    def start(cls, difficulty: Difficulty, adaptive: bool) -> "DifficultyState":
        return cls(level=LEVELS.index(difficulty), streak=0, adaptive=adaptive)

    @property
    def name(self) -> Difficulty:
        return LEVELS[self.level]

    def update(self, quality: int | None) -> str:
        """Feed the quality of the last answer (None = skipped). Returns 'easier' | 'same' | 'harder'."""
        if not self.adaptive:
            return "same"
        q = 1 if quality is None else quality
        before = self.level
        if q <= 2:
            self.level = max(0, self.level - 1)
            self.streak = 0
        elif q >= 4:
            self.streak += 1
            if self.streak >= 2:
                self.level = min(2, self.level + 1)
                self.streak = 0
        else:
            self.streak = 0
        return "same" if self.level == before else ("harder" if self.level > before else "easier")

    def to_doc(self) -> dict:
        return {"level": self.level, "streak": self.streak, "adaptive": self.adaptive}

    @classmethod
    def from_doc(cls, d: dict) -> "DifficultyState":
        return cls(level=d["level"], streak=d["streak"], adaptive=d["adaptive"])
