from __future__ import annotations

from dataclasses import dataclass

from .adapters import DiscordAdapter, MinecraftAdapter, OperatorPCAdapter, VRChatPetAdapter
from .config import IrisConfig
from .llm import SYSTEM_PROMPT, LocalLLM
from .memory import MemoryStore

# Actions that must never run on the model's say-so alone. The agent core
# only *classifies* them here; actually performing one requires the owner's
# explicit approval through whatever surface (CLI/Discord) is in use.
APPROVAL_ACTIONS = ("delete", "external_send", "purchase")

_ACTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "delete": ("削除して", "消して", "delete"),
    "external_send": ("送信して", "送っておいて", "投稿して", "send "),
    "purchase": ("買ってください", "買っておいて", "購入して", "注文して", "purchase"),
}


@dataclass(frozen=True)
class ToolResult:
    tool: str
    ok: bool
    detail: str


class AyameAgent:
    """Local AI agent core.

    Minecraft, Discord and the operator PC are *bodies* (adapters) this
    core may call; none of them is the agent itself. A body that is not
    connected reports so honestly instead of pretending to act.
    """

    def __init__(
        self,
        config: IrisConfig | None = None,
        memory: MemoryStore | None = None,
        llm: LocalLLM | None = None,
    ) -> None:
        self.config = config or IrisConfig.load()
        self.memory = memory or MemoryStore()
        self.llm = llm or LocalLLM(self.config)
        self._adapters = {
            "discord": DiscordAdapter(),
            "minecraft": MinecraftAdapter(),
            "operator-pc": OperatorPCAdapter(),
            "vrchat-pet": VRChatPetAdapter(),
        }

    # --- persona + memory ---------------------------------------------
    def build_system_prompt(self, user_text: str) -> str:
        """Persona prompt plus the memories relevant to this message.

        Keyword hits first; if none, fall back to the most important
        memories so Ayame still knows who she is in a cold conversation.
        """
        memories = self.memory.recall(user_text, limit=5) or self.memory.recall("", limit=5)
        if not memories:
            return SYSTEM_PROMPT
        lines = [f"- {m['summary']}" for m in memories]
        return (
            SYSTEM_PROMPT
            + "\n\nあなたが覚えていること（意味のある記憶）:\n"
            + "\n".join(lines)
            + "\n会話では、この記憶と矛盾しないように答えてください。"
        )

    # --- safety boundary ------------------------------------------------
    def approval_required(self, action: str) -> bool:
        flags = {
            "delete": self.config.require_approval_for_delete,
            "external_send": self.config.require_approval_for_external_send,
            "purchase": self.config.require_approval_for_purchase,
        }
        return flags.get(action, True)  # unknown actions need approval too

    def classify_action(self, user_text: str) -> str | None:
        text = user_text.lower()
        for action, keywords in _ACTION_KEYWORDS.items():
            if any(word in text for word in keywords):
                return action
        return None

    # --- tools / bodies ---------------------------------------------------
    def tool_status(self) -> list[dict[str, object]]:
        return [adapter.status().__dict__ for adapter in self._adapters.values()]

    def call_tool(self, tool: str, command: str) -> ToolResult:
        """Dispatch to a body. Unconnected bodies refuse, honestly."""
        adapter = self._adapters.get(tool)
        if adapter is None:
            return ToolResult(tool, False, f"未知のツールです: {tool}")
        status = adapter.status()
        if not status.enabled:
            return ToolResult(tool, False, f"未接続のため実行できません（{status.detail}）")
        # No adapter is enabled yet; when one is, its real dispatch goes
        # here behind the same approval checks as chat.
        return ToolResult(tool, False, "アダプター有効化後の実装がまだありません")

    # --- one conversation turn -------------------------------------------
    def chat(self, user_text: str, *, source: str = "cli",
             history: list[dict[str, str]] | None = None) -> str:
        self.memory.add_event(source, self.config.owner_name, "message", user_text)
        action = self.classify_action(user_text)
        if action is not None and self.approval_required(action):
            reply = (
                f"それは「{action}」にあたる操作なので、四季の明示的な承認がないと"
                "実行できません。やるかどうか、承認として改めて教えてください。"
            )
        else:
            reply = self.llm.chat(user_text, system_prompt=self.build_system_prompt(user_text),
                                  history=history)
        self.memory.add_event(source, self.config.agent_name, "reply", reply)
        return reply
