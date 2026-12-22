# Iris Core prototype

四季のローカルAIエージェント「アヤメ」（イリス・オートマトンの一員。全体名はイリス）の仮本体です。現在はおちゃのPC上に置き、将来は四季のAI用PCへ移します。

## 役割

- 人格と設計思想を保持する
- 会話と出来事をSQLiteへ記録する
- Discordのメンション、返信、四季のメッセージへ返事すべきか判断する
- ローカルLLM（Ollamaなど）へ接続する
- Discord、Minecraft、操作用PCへのアダプターを分離する
- ChatGPT、Gemini、Claudeを設計・コード相談役として使う境界を分ける
- 危険な操作や規約違反を避け、代替案を探す

## 現在できること

```bash
python3 -m iris_core.cli status
python3 -m iris_core.cli demo
python3 -m iris_core.cli chat "こんにちは"
python3 -m unittest discover -s tests -v
```

`chat` は本体（`iris_core/agent.py`）を通ります: 人格プロンプト＋意味のある記憶を
ローカルLLMへ渡し、削除・外部送信・購入にあたる指示は承認必須としてLLMの前で止めます。
Minecraft / Discord / 操作用PCは本体が呼ぶ身体（アダプター）で、未接続のものは
「未接続」と正直に返します。セットアップとAI用PCへの移行手順は `docs/SETUP.md`。

## まだできないこと

- Discord Gatewayへの常時接続（設計とイベント分類の試作は `docs/DISCORD_GATEWAY.md` と `iris_core/discord_gateway.py`）
- Discord音声通話への参加（設計は `docs/DISCORD_VOICE.md`。AI用PCへ移行後、参加・退出、STT、ローカルLLM、TTSの順に実装）
- Minecraft Botを本体アダプター経由で呼ぶ配線（相棒コマンド自体は別実装で実働済み、本体からの呼び出しは未接続）
- 操作用PCの画面・入力操作

Discord Botトークンはこのリポジトリへ書かないでください。将来AI用PCで常駐させる場合は、そのPCの安全な秘密管理方法で渡します。おちゃのPCでは、既存の安全なDiscord接続と1時間ごとの確認を継続します。

## 設定

`config.example.json` を参考にしてください。秘密情報は設定ファイルへ書かず、環境変数またはOSの秘密管理を使います。
