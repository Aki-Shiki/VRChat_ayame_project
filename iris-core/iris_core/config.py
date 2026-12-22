from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class IrisConfig:
    owner_name: str = "四季"
    agent_name: str = "アヤメ"
    framework_name: str = "イリス・オートマトン"
    timezone: str = "Asia/Tokyo"
    llm_provider: str = "ollama"
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_model: str = "qwen3:4b-instruct-2507-q4_K_M"
    discord_enabled: bool = False
    discord_check_interval_minutes: int = 60
    minecraft_enabled: bool = False
    # Safety boundary: these default to the safe side even if a config
    # file omits them. Turning one off is an explicit owner decision.
    require_approval_for_delete: bool = True
    require_approval_for_external_send: bool = True
    require_approval_for_purchase: bool = True
    allow_public_server_bots: bool = False
    allow_steam_account_automation: bool = False

    @classmethod
    def load(cls, path: Path | None = None) -> "IrisConfig":
        # config.local.json (this machine only, e.g. a smaller model on a
        # weak VM) wins over the shared example when present.
        local_path = ROOT / "config.local.json"
        config_path = path or (local_path if local_path.exists() else ROOT / "config.example.json")
        data = json.loads(config_path.read_text(encoding="utf-8"))
        llm = data.get("llm", {})
        discord = data.get("discord", {})
        minecraft = data.get("minecraft", {})
        safety = data.get("safety", {})
        return cls(
            owner_name=data.get("owner_name", "四季"),
            agent_name=data.get("agent_name", "アヤメ"),
            framework_name=data.get("framework_name", "イリス・オートマトン"),
            timezone=data.get("timezone", "Asia/Tokyo"),
            llm_provider=os.getenv("IRIS_LLM_PROVIDER", llm.get("provider", "ollama")),
            llm_base_url=os.getenv("IRIS_LLM_BASE_URL", llm.get("base_url", "http://127.0.0.1:11434")),
            llm_model=os.getenv("IRIS_LLM_MODEL", llm.get("model", "qwen3:4b-instruct-2507-q4_K_M")),
            discord_enabled=bool(discord.get("enabled", False)),
            discord_check_interval_minutes=int(discord.get("check_interval_minutes", 60)),
            minecraft_enabled=bool(minecraft.get("enabled", False)),
            require_approval_for_delete=bool(safety.get("require_approval_for_delete", True)),
            require_approval_for_external_send=bool(
                safety.get("require_approval_for_external_send", True)
            ),
            require_approval_for_purchase=bool(safety.get("require_approval_for_purchase", True)),
            allow_public_server_bots=bool(safety.get("allow_public_server_bots", False)),
            allow_steam_account_automation=bool(
                safety.get("allow_steam_account_automation", False)
            ),
        )
