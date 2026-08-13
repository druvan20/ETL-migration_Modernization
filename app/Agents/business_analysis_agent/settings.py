"""Runtime settings for the Business Analysis & Future-State Agent."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, SecretStr


class BusinessAnalysisAgentSettings(BaseModel):
    """Environment-driven settings for production and local runs."""

    model_config = ConfigDict(extra="forbid")

    enable_llm: bool = True
    openai_api_key: SecretStr | None = None
    model: str = "gpt-5.5"
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    reasoning_effort: Literal["low", "medium", "high", "xhigh"] = "medium"
    max_revisions: int = Field(default=1, ge=0, le=3)
    persist_artifacts: bool = True
    output_dir: Path | None = None
    require_hitl_ack: bool = False

    @property
    def llm_available(self) -> bool:
        return bool(self.enable_llm and self.openai_api_key and self.openai_api_key.get_secret_value())


def load_ba_settings() -> BusinessAnalysisAgentSettings:
    """Load settings from `.env`/environment without requiring an API key."""

    load_dotenv()
    output_dir = os.getenv("BA_AGENT_OUTPUT_DIR")
    return BusinessAnalysisAgentSettings(
        enable_llm=_env_bool("BA_AGENT_ENABLE_LLM", True),
        openai_api_key=_secret_or_none(os.getenv("OPENAI_API_KEY")),
        model=os.getenv("BA_AGENT_MODEL", "gpt-5.5"),
        temperature=float(os.getenv("BA_AGENT_TEMPERATURE", "0")),
        reasoning_effort=os.getenv("BA_AGENT_REASONING_EFFORT", "medium"),
        max_revisions=int(os.getenv("BA_AGENT_MAX_REVISIONS", "1")),
        persist_artifacts=_env_bool("BA_AGENT_PERSIST_ARTIFACTS", True),
        output_dir=Path(output_dir) if output_dir else None,
        require_hitl_ack=_env_bool("BA_AGENT_REQUIRE_HITL_ACK", False),
    )


def _secret_or_none(value: str | None) -> SecretStr | None:
    if value is None or not value.strip() or value.strip() == "sk-replace-me":
        return None
    return SecretStr(value.strip())


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}

