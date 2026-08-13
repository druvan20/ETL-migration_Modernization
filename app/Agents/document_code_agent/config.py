# filename: config.py

"""Centralised configuration loaded from environment variables.

All tunables for Agent 2 live here so nodes and LLM clients never read os.environ
directly. Values are loaded once at import time.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH if ENV_PATH.exists() else None)


class Settings(BaseModel):
    """Strongly-typed settings object consumed across the agent."""

    # ---- OpenAI ----
    openai_api_key: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_base_url: str | None = Field(
        default_factory=lambda: os.getenv("OPENAI_BASE_URL") or None
    )
    openai_model_heavy: str = Field(
        default_factory=lambda: os.getenv("OPENAI_MODEL_HEAVY", "gpt-4o")
    )
    openai_model_light: str = Field(
        default_factory=lambda: os.getenv("OPENAI_MODEL_LIGHT", "gpt-4o-mini")
    )
    openai_temperature_default: float = Field(
        default_factory=lambda: float(os.getenv("OPENAI_TEMPERATURE_DEFAULT", "0.1"))
    )
    llm_retries: int = Field(
        default_factory=lambda: int(os.getenv("DOC_AGENT_LLM_RETRIES", "3"))
    )

    # ---- Filesystem ----
    output_dir: Path = Field(
        default_factory=lambda: Path(os.getenv("DOC_AGENT_OUTPUT_DIR", "./outputs"))
    )
    checkpoint_dir: Path = Field(
        default_factory=lambda: Path(
            os.getenv("DOC_AGENT_CHECKPOINT_DIR", "./outputs/checkpoints")
        )
    )
    trace_dir: Path = Field(
        default_factory=lambda: Path(
            os.getenv("DOC_AGENT_TRACE_DIR", "./outputs/traces")
        )
    )

    # ---- Behaviour ----
    low_confidence_threshold: float = Field(
        default_factory=lambda: float(
            os.getenv("DOC_AGENT_LOW_CONFIDENCE_THRESHOLD", "0.7")
        )
    )
    max_patch_attempts: int = Field(
        default_factory=lambda: int(os.getenv("DOC_AGENT_MAX_PATCH_ATTEMPTS", "3"))
    )

    # ---- Metadata ----
    agent_name: str = "document_code_agent"
    agent_version: str = "0.1.0"

    def ensure_dirs(self) -> None:
        """Create required output directories if they do not exist."""
        for d in (self.output_dir, self.checkpoint_dir, self.trace_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
