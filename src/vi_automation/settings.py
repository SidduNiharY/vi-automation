"""Environment-backed runtime settings with safe fail-closed defaults."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Global V&I Automation settings loaded from VI_* environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="VI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # VSEC-28: Cloud AI is OFF by default.
    allow_cloud_ai: bool = False
    autopublish_enabled: bool = False

    # Scheduling & TechRadarBrain coexistence (VSEC-40)
    timezone: str = "Asia/Kolkata"
    gpu_blackout_windows: tuple[tuple[str, str], ...] = (
        ("01:00", "05:00"),
        ("06:20", "06:45"),
    )
    primary_render_window: tuple[str, str] = ("05:15", "06:15")
    gpu_lock_path: Path = Path("/run/gpu-arbiter/gpu.lock")
    gpu_max_used_mib: int = Field(default=1500, ge=0)
    gpu_max_util_pct: int = Field(default=15, ge=0, le=100)

    # Part D operational $0 guardrails
    min_free_disk_gb: int = Field(default=25, ge=1)
    temp_purge_days: int = Field(default=7, ge=1)
    oauth_google_warn_hours: int = Field(default=48, ge=1)
    oauth_meta_refresh_day: int = Field(default=45, ge=1, le=59)
    max_8gram_overlap: float = Field(default=0.15, ge=0.0, le=1.0)
    default_jitter_min_minutes: int = Field(default=15, ge=0, le=120)
    default_jitter_max_minutes: int = Field(default=45, ge=0, le=120)

    # Networking & offline model safety (VSEC-05, VSEC-19)
    squid_proxy_url: str = "http://10.250.20.2:3128"
    hf_hub_offline: bool = True
    trust_remote_code: bool = False

    # Paths
    data_dir: Path = Path("data")
    secrets_dir: Path = Path("secrets")
    profiles_dir: Path = Path("config/profiles")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    return Settings()
