from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "SmartHire API"
    environment: Literal["development", "test", "production"] = "development"

    # Database
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "smarthire"

    # Auth
    jwt_secret: str = Field(default="change-me-in-env", min_length=16)
    jwt_algorithm: str = "HS256"
    access_token_ttl_min: int = 15
    refresh_token_ttl_days: int = 7
    refresh_cookie_name: str = "smarthire_refresh"
    bcrypt_rounds: int = 12

    # CORS (comma separated in env)
    cors_origins: str = "http://localhost:5173"

    # Rate limiting
    rate_limit_enabled: bool = True
    auth_rate_limit: str = "10/minute"

    # Storage
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_dir: Path = BACKEND_DIR / "storage"
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_endpoint_url: str | None = None
    max_resume_mb: int = 5

    # LLM (kie.ai, OpenAI-compatible chat). "fake" = offline canned responses (tests / dev without a key).
    llm_provider: Literal["kie", "fake"] = "kie"
    kie_api_key: SecretStr | None = None
    kie_base_url: str = "https://api.kie.ai"
    kie_model: str = "gemini-3-8-flash-openai"
    llm_timeout_s: float = 30.0  # one attempt (typical kie.ai reply: 7-15 s)
    llm_budget_s: float = 60.0  # whole call including retries; after this the engine falls back
    llm_retries: int = 2
    interview_rate_limit: str = "10/hour"

    # Speech-to-text (local faster-whisper). "auto" picks per device: CPU → small/int8/beam 1,
    # CUDA GPU → large-v3-turbo/float16/beam 5. "fake" = canned transcripts (tests), "none" = voice answers off.
    stt_provider: Literal["whisper", "fake", "none"] = "whisper"
    whisper_model: str = "auto"
    whisper_device: Literal["auto", "cpu", "cuda"] = "auto"
    whisper_compute_type: str = "auto"
    whisper_beam_size: int | Literal["auto"] = "auto"
    whisper_concurrency: int = Field(default=1, ge=1, le=8)
    whisper_preload: bool = True
    whisper_model_dir: Path | None = None
    answer_max_seconds: int = Field(default=180, ge=10, le=600)
    max_audio_mb: int = 10
    max_takes_per_question: int = 3
    speech_rate_limit: str = "60/hour"

    # Text-to-speech fallback (ElevenLabs) for languages the candidate's browser has no voice for (e.g. Urdu in
    # Chrome). The browser voice is always tried first. "none" = off (tests). Off as well when the key/voice is unset.
    tts_provider: Literal["elevenlabs", "none"] = "elevenlabs"
    elevenlabs_api_key: SecretStr | None = None
    elevenlabs_voice_id: str | None = Field(
        default=None, validation_alias=AliasChoices("ELEVENLABS_VOICE_ID", "VOICE_ID")
    )
    # Built-in (premade) voice used when the chosen voice needs a paid plan (free plans get HTTP 402 for Voice
    # Library voices). Default: "Daniel". Empty = no fallback.
    elevenlabs_fallback_voice_id: str = "onwK4e9ZLuTAKqWW03F9"
    # Urdu needs eleven_v4_turbo / eleven_v4 / eleven_v3 (not multilingual_v2 or flash_v2_5).
    elevenlabs_model: str = "eleven_v4_turbo"
    elevenlabs_base_url: str = "https://api.elevenlabs.io"
    tts_timeout_s: float = 20.0
    tts_rate_limit: str = "120/hour"

    # Facial analysis (Module 5). The browser tracks the face with MediaPipe (eye contact, blinks, head pose) and
    # sends ~2 s windows with a few face crops; the server classifies the crops into 7 emotions with DeepFace.
    # "fake" = canned emotions (tests), "none" = facial analysis off. No images or video are stored.
    vision_provider: Literal["deepface", "fake", "none"] = "deepface"
    vision_preload: bool = True
    vision_concurrency: int = Field(default=2, ge=1, le=8)
    vision_max_crops: int = Field(default=4, ge=0, le=8)  # face crops per window
    vision_max_crop_kb: int = 40
    vision_rate_limit: str = "3600/hour"  # one window every 2 s ≈ 1800/hour per candidate

    @field_validator("local_storage_dir", mode="after")
    @classmethod
    def _absolute_storage_dir(cls, v: Path) -> Path:
        return v if v.is_absolute() else (BACKEND_DIR / v).resolve()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_resume_bytes(self) -> int:
        return self.max_resume_mb * 1024 * 1024

    @property
    def cookie_secure(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
