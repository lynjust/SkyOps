"""
SkyOps detailed comment: Shared application configuration loader.

English learning note:
- `config/config.ini` is the single local file for LLM API settings, UDP command ingress, Redis memory, and microservice toggles.
- `SKYOPS_CONFIG` can override the path so tests, scripts, or deployments can use a different file.

中文说明：这里读取 config.ini，保存 LLM、UDP、Redis、多微服务开关等本地配置。
"""

from __future__ import annotations

import configparser
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LLMSettings:
    """OpenAI-compatible LLM endpoint settings."""

    provider: str
    base_url: str
    model_id: str
    api_key: str


@dataclass(frozen=True)
class IntentRecallLLMSettings:
    """OpenAI-compatible small-model settings for intent tool recall."""

    enabled: bool
    provider: str
    base_url: str
    model_id: str
    api_key: str
    timeout_sec: float
    max_candidates: int


@dataclass(frozen=True)
class UDPSettings:
    """UDP command-ingress settings used by the backend listener."""

    enabled: bool
    host: str
    port: int


@dataclass(frozen=True)
class ServiceSettings:
    """Feature flags for MVP microservice-style responders."""

    nlu_enabled: bool
    rejection_enabled: bool
    intent_enabled: bool
    chat_enabled: bool
    dashboard_enabled: bool


@dataclass(frozen=True)
class RedisSettings:
    """Redis cache settings for conversation memory."""

    enabled: bool
    url: str
    key_prefix: str
    short_term_ttl_sec: int
    working_ttl_sec: int
    long_term_ttl_sec: int


@dataclass(frozen=True)
class PersistenceSettings:
    """Local persistence settings for audit and approval durability."""

    enabled: bool
    data_dir: str


@dataclass(frozen=True)
class AgenticSettings:
    """Feature flags for optional LLM-driven agentic stages."""

    llm_rewrite_enabled: bool
    llm_dag_planner_enabled: bool
    llm_subagents_enabled: bool


@dataclass(frozen=True)
class AppSettings:
    """Combined immutable settings object returned to backend modules."""

    llm: LLMSettings
    intent_recall_llm: IntentRecallLLMSettings
    udp: UDPSettings
    services: ServiceSettings
    redis: RedisSettings
    persistence: PersistenceSettings
    agentic: AgenticSettings


def default_config_path() -> Path:
    """Return the shared project-level INI file used by every SkyOps process."""

    env_path = os.getenv("SKYOPS_CONFIG")
    if env_path:
        return Path(env_path)
    return Path(__file__).resolve().parents[2] / "config" / "config.ini"


def _env_disabled(name: str) -> bool:
    return os.getenv(name, "false").lower() in {"1", "true", "yes", "on"}


def load_settings(path: str | Path | None = None) -> AppSettings:
    """Load settings from INI while keeping sensible local-development fallbacks."""

    config_path = Path(path) if path else default_config_path()
    parser = configparser.ConfigParser()
    parser.read(config_path, encoding="utf-8-sig")
    disable_agentic_llm = _env_disabled("SKYOPS_DISABLE_AGENTIC_LLM")
    return AppSettings(
        llm=LLMSettings(
            provider=os.getenv("SKYOPS_LLM_PROVIDER") or parser.get("llm", "provider", fallback="openai"),
            base_url=os.getenv("SKYOPS_LLM_BASE_URL") or parser.get("llm", "base_url", fallback="https://api.openai.com/v1"),
            model_id=os.getenv("SKYOPS_LLM_MODEL_ID") or parser.get("llm", "model_id", fallback="gpt-4.1-mini"),
            api_key=os.getenv("SKYOPS_LLM_API_KEY") or parser.get("llm", "api_key", fallback=""),
        ),
        intent_recall_llm=IntentRecallLLMSettings(
            enabled=(
                os.getenv("SKYOPS_ENABLE_LLM_INTENT_RECALL", "").lower() in {"1", "true", "yes", "on"}
                or parser.getboolean("intent_recall_llm", "enabled", fallback=False)
            ),
            provider=os.getenv("SKYOPS_INTENT_RECALL_LLM_PROVIDER") or parser.get("intent_recall_llm", "provider", fallback=parser.get("llm", "provider", fallback="openai")),
            base_url=os.getenv("SKYOPS_INTENT_RECALL_LLM_BASE_URL") or parser.get("intent_recall_llm", "base_url", fallback=parser.get("llm", "base_url", fallback="https://api.openai.com/v1")),
            model_id=os.getenv("SKYOPS_INTENT_RECALL_LLM_MODEL_ID") or parser.get("intent_recall_llm", "model_id", fallback=parser.get("llm", "model_id", fallback="gpt-4.1-mini")),
            api_key=os.getenv("SKYOPS_INTENT_RECALL_LLM_API_KEY") or parser.get("intent_recall_llm", "api_key", fallback=parser.get("llm", "api_key", fallback="")),
            timeout_sec=float(os.getenv("SKYOPS_INTENT_RECALL_LLM_TIMEOUT_SEC") or parser.getfloat("intent_recall_llm", "timeout_sec", fallback=20.0)),
            max_candidates=int(os.getenv("SKYOPS_INTENT_RECALL_MAX_CANDIDATES") or parser.getint("intent_recall_llm", "max_candidates", fallback=8)),
        ),
        udp=UDPSettings(
            enabled=parser.getboolean("udp", "enabled", fallback=True),
            host=parser.get("udp", "host", fallback="127.0.0.1"),
            port=parser.getint("udp", "port", fallback=9050),
        ),
        services=ServiceSettings(
            nlu_enabled=parser.getboolean("services", "nlu_enabled", fallback=True),
            rejection_enabled=parser.getboolean("services", "rejection_enabled", fallback=True),
            intent_enabled=parser.getboolean("services", "intent_enabled", fallback=True),
            chat_enabled=parser.getboolean("services", "chat_enabled", fallback=True),
            dashboard_enabled=parser.getboolean("services", "dashboard_enabled", fallback=True),
        ),
        redis=RedisSettings(
            enabled=parser.getboolean("redis", "enabled", fallback=False),
            url=parser.get("redis", "url", fallback="redis://127.0.0.1:6379/0"),
            key_prefix=parser.get("redis", "key_prefix", fallback="skyops"),
            short_term_ttl_sec=parser.getint("redis", "short_term_ttl_sec", fallback=86400),
            working_ttl_sec=parser.getint("redis", "working_ttl_sec", fallback=604800),
            long_term_ttl_sec=parser.getint("redis", "long_term_ttl_sec", fallback=2592000),
        ),
        persistence=PersistenceSettings(
            enabled=parser.getboolean("persistence", "enabled", fallback=True),
            data_dir=parser.get("persistence", "data_dir", fallback=str(Path(__file__).resolve().parents[2] / "data")),
        ),
        agentic=AgenticSettings(
            llm_rewrite_enabled=(
                parser.getboolean("agentic", "llm_rewrite_enabled", fallback=False)
                and not disable_agentic_llm
                and not _env_disabled("SKYOPS_DISABLE_REWRITE_LLM")
            ),
            llm_dag_planner_enabled=(
                parser.getboolean("agentic", "llm_dag_planner_enabled", fallback=False)
                and not disable_agentic_llm
                and not _env_disabled("SKYOPS_DISABLE_TASKGRAPH_LLM")
            ),
            llm_subagents_enabled=(
                parser.getboolean("agentic", "llm_subagents_enabled", fallback=False)
                and not disable_agentic_llm
                and not _env_disabled("SKYOPS_DISABLE_SUBAGENT_LLM")
            ),
        ),
    )
