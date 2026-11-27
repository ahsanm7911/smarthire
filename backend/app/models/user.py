import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Role = Literal["candidate", "admin"]
Language = Literal["en", "ur"]
ExperienceLevel = Literal["student", "fresh_graduate", "junior", "mid", "senior"]

PASSWORD_RULE = "Password must be 8-128 characters and contain at least one letter and one digit."


def validate_password_strength(v: str) -> str:
    if not (8 <= len(v) <= 128) or not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError(PASSWORD_RULE)
    return v


def _normalise_email(v: str) -> str:
    return v.strip().lower()


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterRequest(_Strict):
    email: EmailStr
    password: str
    full_name: str = Field(min_length=2, max_length=100)

    _norm = field_validator("email", mode="after")(_normalise_email)
    _pw = field_validator("password")(validate_password_strength)


class LoginRequest(_Strict):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    _norm = field_validator("email", mode="after")(_normalise_email)


class UserUpdate(_Strict):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    phone: str | None = Field(default=None, max_length=20, pattern=r"^[0-9+\-\s()]*$")
    field_of_interest: str | None = Field(default=None, max_length=100)
    experience_level: ExperienceLevel | None = None
    preferred_language: Language | None = None


class PasswordChange(_Strict):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str

    _pw = field_validator("new_password")(validate_password_strength)


class UserOut(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    role: Role
    phone: str | None = None
    field_of_interest: str | None = None
    experience_level: ExperienceLevel | None = None
    preferred_language: Language = "en"
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_doc(cls, doc: dict) -> "UserOut":
        return cls(id=str(doc["_id"]), **{k: v for k, v in doc.items() if k in cls.model_fields})


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserOut
