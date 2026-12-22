from __future__ import annotations

import argparse
import json

from . import __version__
from .adapters import DiscordAdapter, MinecraftAdapter, OperatorPCAdapter, VRChatPetAdapter
from .agent import AyameAgent
from .config import IrisConfig
from .llm import LocalLLM
from .memory import MemoryStore
from .policy import IncomingMessage, decide_reply


def status() -> dict[str, object]:
    config = IrisConfig.load()
    memory = MemoryStore()
    llm = LocalLLM(config)
    adapters = [DiscordAdapter().status(), MinecraftAdapter().status(), OperatorPCAdapter().status(), VRChatPetAdapter().status()]
    return {
        "agent": config.agent_name,
        "owner": config.owner_name,
        "version": __version__,
        "timezone": config.timezone,
        "memory_events": memory.count_events(),
        "memories": memory.count_memories(),
        "llm": {
            "provider": config.llm_provider,
            "base_url": config.llm_base_url,
            "model": config.llm_model,
            "available": llm.available(),
        },
        "adapters": [adapter.__dict__ for adapter in adapters],
        "safety": {
            "require_approval_for_delete": config.require_approval_for_delete,
            "require_approval_for_external_send": config.require_approval_for_external_send,
            "require_approval_for_purchase": config.require_approval_for_purchase,
            "allow_public_server_bots": config.allow_public_server_bots,
            "allow_steam_account_automation": config.allow_steam_account_automation,
        },
    }


def demo() -> list[dict[str, object]]:
    samples = [
        IncomingMessage("discord", "🍵茶所", "四季", "今日は何をしようか", True, False, False, False, True),
        IncomingMessage("discord", "雑談", "誰か", "@イリス おはよう", False, False, True, False, False),
        IncomingMessage("discord", "雑談", "別のBot", "@イリス こんにちは", False, True, True, False, False),
        IncomingMessage("discord", "雑談", "誰か", "今日はいい天気", False, False, False, False, False),
    ]
    return [
        {"author": sample.author, "content": sample.content, "decision": decide_reply(sample).__dict__}
        for sample in samples
    ]


def main() -> None:
    parser = argparse.ArgumentParser(prog="iris-core")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("status")
    subparsers.add_parser("demo")
    chat_parser = subparsers.add_parser("chat")
    chat_parser.add_argument("text")
    subparsers.add_parser("talk")  # interactive multi-turn conversation
    subparsers.add_parser("hello")  # fixed first greeting, for setup checks
    remember_parser = subparsers.add_parser("remember")
    remember_parser.add_argument("kind")
    remember_parser.add_argument("title")
    remember_parser.add_argument("summary")
    remember_parser.add_argument("--why", default="")
    remember_parser.add_argument("--importance", type=int, default=3)
    remember_parser.add_argument("--confidence", type=float, default=0.8)
    remember_parser.add_argument("--tags", default="")
    recall_parser = subparsers.add_parser("recall")
    recall_parser.add_argument("query", nargs="?", default="")
    args = parser.parse_args()

    if args.command == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))
    elif args.command == "demo":
        print(json.dumps(demo(), ensure_ascii=False, indent=2))
    elif args.command == "hello":
        print(AyameAgent().chat("こんにちは、アヤメ。AI用PCに引っ越してきたよ"))
    elif args.command == "talk":
        agent = AyameAgent()
        history: list[dict[str, str]] = []
        print("アヤメと会話できます。終わるときは /bye と打ってください。")
        while True:
            try:
                text = input("四季> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not text:
                continue
            if text in ("/bye", "/quit", "おわり"):
                print("アヤメ> またね、四季。")
                break
            reply = agent.chat(text, source="cli-talk", history=history)
            print(f"アヤメ> {reply}")
            history.append({"role": "user", "content": text})
            history.append({"role": "assistant", "content": reply})
            history = history[-20:]
    elif args.command == "chat":
        # Through the agent core: persona + memories in, safety gate on,
        # event log written on both sides.
        print(AyameAgent().chat(args.text))
    elif args.command == "remember":
        memory = MemoryStore()
        memory_id = memory.remember(
            args.kind, args.title, args.summary, why_it_matters=args.why,
            importance=args.importance, confidence=args.confidence,
            tags=[t for t in args.tags.split(",") if t], source="cli",
        )
        print(json.dumps({"remembered": memory_id}, ensure_ascii=False))
    elif args.command == "recall":
        print(json.dumps(MemoryStore().recall(args.query), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
