"""Application settings. Every runtime knob lives here and is read from the environment."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Env = Literal["development", "test", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    # App
    env: Env = "development"
    app_name: str = "JobPilot"
    version: str = "0.1.0"
    app_base_url: str = "http://localhost:3000"
    log_level: str = "INFO"
    log_json: bool | None = None  # default: JSON outside development

    # Database
    mongodb_uri: str = "mongodb://localhost:27017/?directConnection=true"
    mongodb_db: str = "jobpilot"
    mongodb_timeout_ms: int = 5000

    # LLMs
    anthropic_api_key: SecretStr | None = None
    llm_model_reasoning: str = "claude-sonnet-5-5"
    llm_model_extraction: str = "claude-haiku-5-5"
    llm_temperature_extraction: float = 0.0
    llm_temperature_reasoning: float = 0.0
    llm_temperature_rewrite: float = 0.3
    llm_max_tokens: int = 4096
    # USD per million tokens: {model: {"input": x, "output": y, "cache_read": z}}
    llm_prices: dict[str, dict[str, float]] = Field(
        default_factory=lambda: {
            "claude-sonnet-5-5": {"input": 3.0, "output": 15.0, "cache_read": 0.3},
            "claude-haiku-5-5": {"input": 1.0, "output": 5.0, "cache_read": 0.1},
            "fake": {"input": 0.0, "output": 0.0, "cache_read": 0.0},
        }
    )

    # Embeddings
    voyage_api_key: SecretStr | None = None
    embedding_model: str = "voyage-3.5"
    embedding_dimensions: int = 1024

    fake_llm: bool = False
    llm_fixtures_dir: str = "tests/fixtures/llm"

    # Job sources
    adzuna_app_id: str | None = None
    adzuna_app_key: SecretStr | None = None
    adzuna_countries: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["in", "us", "gb", "de", "nl"]
    )
    job_sources: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["adzuna", "greenhouse", "lever", "ashby"]
    )
    ingest_interval_minutes: int = 120
    job_close_after_days: int = 7
    job_stale_after_days: int = 30
    analysis_concurrency: int = 5
    adzuna_daily_budget: int = 200
    worker_lock_ttl_seconds: int = 1800
    # Cloud Run sets PORT; the worker then serves /healthz there. Unset locally = no server.
    worker_health_port: int | None = Field(
        default=None, validation_alias=AliasChoices("worker_health_port", "PORT")
    )
    worker_shutdown_seconds: float = 8.0
    ingest_on_start: bool = False

    # Email
    email_provider: Literal["mailpit", "resend", "fake"] = "mailpit"
    resend_api_key: SecretStr | None = None
    email_from: str = "JobPilot <digest@jobpilot.local>"
    smtp_host: str = "localhost"
    smtp_port: int = 1025

    # Auth
    session_secret: SecretStr = SecretStr("dev-session-secret-change-me")
    signing_secret: SecretStr = SecretStr("dev-signing-secret-change-me")
    otp_secret: SecretStr = SecretStr("dev-otp-secret-change-me")
    allowed_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)
    otp_ttl_minutes: int = 10
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60
    otp_max_requests_per_email_hour: int = 6
    otp_max_requests_per_ip_hour: int = 30
    # "<per user>/<per IP>/<window minutes>"; 0 turns one side off (S61).
    rate_limits: dict[str, str] = Field(
        default_factory=lambda: {
            "verify_code": "0/30/60",
            "upload": "30/60/60",
            "submit_job": "20/60/60",
            "tailor": "30/60/60",
            "outreach": "30/60/60",
            "run_now": "10/30/60",
            "export": "10/30/60",
        }
    )
    # Proxies in front of the API that append to X-Forwarded-For (Cloud Run: the web app's
    # rewrite + Google's front end). 0 = ignore the header and use the peer address.
    trusted_proxy_hops: int = 0
    # Upload parsing limits (zip bombs, huge or slow PDFs).
    parse_timeout_seconds: float = 30
    max_pdf_pages: int = 30
    max_docx_uncompressed_bytes: int = 50 * 1024 * 1024
    session_ttl_days: int = 30
    session_cookie_name: str = "jp_session"
    signed_link_ttl_days: int = 14

    # Files
    file_encryption_key: SecretStr | None = None
    max_upload_bytes: int = 5 * 1024 * 1024

    # Matching (weights and thresholds are config, not code)
    match_weight_skills: float = 0.45
    match_weight_seniority: float = 0.2
    match_weight_domain: float = 0.15
    match_weight_semantic: float = 0.2
    match_candidate_limit: int = 300
    match_recent_days: int = 14
    match_shortlist_size: int = 25
    match_shortlist_margin: int = 15
    match_stale_penalty: int = 10
    match_assess_concurrency: int = 4

    # Tailoring
    tailor_max_attempts: int = 2  # rewrite attempts before the untailored fallback
    tailor_evidence_items: int = 12

    # Digest
    digest_lead_minutes: int = 45
    # "~6h saved" in the sidebar: minutes a person would spend per job found / resume tailored.
    minutes_saved_per_sent_job: int = 8
    minutes_saved_per_tailored_resume: int = 25
    email_link_max_age_days: int = 14
    empty_streak_nudge: int = 3

    # Observability
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "jobpilot"

    @field_validator("allowed_emails", "job_sources", "adzuna_countries", mode="before")
    @classmethod
    def _split_csv(cls, v: object) -> object:
        if isinstance(v, str):
            return [p.strip().lower() for p in v.split(",") if p.strip()]
        return v

    @model_validator(mode="after")
    def _production_is_not_dev(self) -> "Settings":
        """A production process must never start with the dev secrets or fake models."""
        if self.env != "production":
            return self
        weak = [
            name
            for name in ("session_secret", "signing_secret", "otp_secret")
            if getattr(self, name).get_secret_value().endswith("change-me")
        ]
        if weak:
            raise ValueError(f"production needs real values for: {', '.join(weak)}")
        if self.fake_llm:
            raise ValueError("FAKE_LLM must be off in production")
        return self

    @model_validator(mode="after")
    def _weights_sum_to_one(self) -> "Settings":
        total = (
            self.match_weight_skills
            + self.match_weight_seniority
            + self.match_weight_domain
            + self.match_weight_semantic
        )
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"match weights must sum to 1 (got {total:.3f})")
        return self

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def uses_https(self) -> bool:
        """Secure cookies and HSTS whenever the app is served over HTTPS (staging too)."""
        return self.app_base_url.startswith("https://")

    @property
    def use_json_logs(self) -> bool:
        return self.log_json if self.log_json is not None else self.env != "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
