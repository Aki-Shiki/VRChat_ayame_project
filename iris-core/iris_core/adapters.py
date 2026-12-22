from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AdapterStatus:
    name: str
    enabled: bool
    detail: str


class DiscordAdapter:
    """Discord boundary.

    On Ocha's PC this intentionally stays disabled: Discord access continues
    through the existing secure connection and hourly agent checks. On Shiki's
    AI PC, this adapter can later own a Gateway connection with a locally
    managed bot token.
    """

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            "discord",
            False,
            "おちゃの安全な接続で1時間ごとに確認中。Gatewayと音声通話を設計済み。常時接続はAI用PCへ移行後に有効化",
        )


class MinecraftAdapter:
    def status(self) -> AdapterStatus:
        return AdapterStatus(
            "minecraft",
            False,
            "Paper + Mineflayer構成を予定。非公開個人サーバー専用",
        )


class VRChatPetAdapter:
    """VRChat pet-gimmick boundary (OSC, disclosed AI pet on the avatar).

    Sending goes through iris_core.vrchat_osc on localhost. Ayame never
    drives /input/* movement and never impersonates a human player.
    """

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            "vrchat-pet",
            False,
            "OSC試作（チャットボックス／アバターパラメータ）実装済み。"
            "四季のPCでOSC有効化とペットギミック組み込み後に有効化",
        )


class OperatorPCAdapter:
    def status(self) -> AdapterStatus:
        return AdapterStatus(
            "operator-pc",
            False,
            "許可された操作だけを受け付ける常駐プログラムを後で実装",
        )
