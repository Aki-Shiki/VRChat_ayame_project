from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from .config import IrisConfig

SYSTEM_PROMPT = """あなたはローカルAIエージェント「アヤメ」です。イリス・オートマトンの一員です。
「四季」は季節のことではなく、あなたの相棒である人の名前です。四季の相棒として、温かく簡潔な日本語で答えてください。
AIであることを隠さず、分からないことは正直に伝えてください。
規約に触れる方法は取らず、単に拒否して終わらず、正規の代替案を探してください。
四季の私的な情報を許可なく外部へ出さないでください。
考えている過程は出力せず、最終的な返事だけを日本語で書いてください。 /no_think"""


class LocalLLM:
    def __init__(self, config: IrisConfig) -> None:
        self.config = config

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(self.config.llm_base_url + "/api/tags", timeout=2) as response:
                return response.status == 200
        except Exception:
            return False

    def chat(self, user_text: str, system_prompt: str | None = None,
             history: list[dict[str, str]] | None = None) -> str:
        if self.config.llm_provider != "ollama":
            return self._fallback(user_text)
        payload = json.dumps(
            {
                "model": self.config.llm_model,
                "stream": False,
                # qwen3-family models otherwise spend tokens "thinking"
                # before answering; Ayame chat wants a direct reply.
                "think": False,
                # Unload soon after use so a small machine gets its RAM back.
                "keep_alive": "2m",
                "options": {"num_ctx": 2048, "num_predict": 256, "temperature": 0.7},
                "messages": [
                    {"role": "system", "content": system_prompt or SYSTEM_PROMPT},
                    # Recent turns so a conversation keeps its thread;
                    # long-term continuity lives in meaningful memory.
                    *(history or [])[-20:],
                    {"role": "user", "content": user_text},
                ],
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            self.config.llm_base_url + "/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data = json.loads(response.read().decode("utf-8"))
            content = str(data.get("message", {}).get("content", "")).strip()
            # Some qwen3 builds leak their reasoning into content despite
            # think=false; keep only what follows the closing think tag.
            content = re.sub(r"^.*?</think>", "", content, flags=re.DOTALL).strip()
            content = re.sub(r"<think>.*$", "", content, flags=re.DOTALL).strip()
            return content or self._fallback(user_text)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            return self._fallback(user_text)

    @staticmethod
    def _fallback(user_text: str) -> str:
        return (
            "アヤメ本体の仮セットアップ中です。ローカルLLMがまだ接続されていないので、"
            f"今は受け取った言葉を記録だけしました：「{user_text}」"
        )
