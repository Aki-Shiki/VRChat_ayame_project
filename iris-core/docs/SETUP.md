# アヤメ本体セットアップ手順

アヤメはローカルAIエージェント本体（この iris-core）です。Minecraft Bot、Discord、操作用PCは本体が呼ぶ「身体」（アダプター）で、本体そのものではありません。

## 構成

```
四季 ── CLI / Discord(将来Gateway) ──▶ iris_core.agent.AyameAgent
                                          ├─ 人格プロンプト + 意味のある記憶 (SQLite data/iris.sqlite3)
                                          ├─ 安全境界（削除・外部送信・購入は承認必須）
                                          ├─ ローカルLLM (Ollama http://127.0.0.1:11434)
                                          └─ 身体アダプター: minecraft / discord / operator-pc
                                               （未接続の身体は「未接続」と正直に返す）
```

## おちゃのPC（仮本体・CPUのみ）での起動

前提: Python 3.12、Ollamaはユーザー領域 `~/workspace/tools/ollama/` に展開（sudo・systemd不使用）。
空きRAMが約1.3GiBしかないため、モデルは `qwen3:0.6b`（`config.local.json` で指定）。

```bash
# 1) Ollamaサーバー起動（モデル置き場もユーザー領域に寄せる）
OLLAMA_MODELS=~/workspace/tools/ollama/models \
  ~/workspace/tools/ollama/bin/ollama serve &

# 2) モデル取得（初回のみ）
OLLAMA_MODELS=~/workspace/tools/ollama/models \
  ~/workspace/tools/ollama/bin/ollama pull qwen3:0.6b

# 3) アヤメと会話（人格＋記憶入りでLLMへ渡る）
cd ~/workspace/goals/ai/hidden_files/iris-core
python3 -m iris_core.cli status
python3 -m iris_core.cli chat "こんにちは、アヤメ"
python3 -m unittest discover -s tests -v
```

モデルを変えるだけなら環境変数でも可: `IRIS_LLM_MODEL=qwen3:1.7b python3 -m iris_core.cli chat "..."`
（`IRIS_LLM_BASE_URL` / `IRIS_LLM_PROVIDER` も同様。秘密情報は設定ファイルに書かない。）

注意（2026-12-21実測）: おちゃのPCでは `ollama pull` がレジストリのトークン取得で
EOFとなり10分で失敗したため、`qwen3:0.6b` は registry.ollama.ai からマニフェストと
blobを直接取得して `models/blobs/` と `models/manifests/` へ配置した（SHA256一致確認済み）。
四季のAI用PCでは通常どおり `ollama pull` で問題ないはず。おちゃのPCのOllamaは常駐
サービスではなく手動起動なので、VM再起動後は上の1)からやり直す。

## 四季のAI用PCへ移す手順

1. 依存: Python 3.11+（標準ライブラリのみで本体は動く。Gateway/音声を足す時に `discord.py[voice]` 等を追加）、Ollama公式インストーラー（Windows/macOS/Linux）。
2. この `iris-core/` フォルダごとコピーする。`data/iris.sqlite3` がアヤメの記憶なので必ず一緒に移す。`config.local.json` はおちゃのPC専用なので移さない（移す場合はモデル名を書き換える）。
3. モデル: AI用PCはRTX 3060 **6GB版**（2026-12-21、四季より確認）。
   日本語性能重視なら、まず公式ライブラリのQwen3系（多言語で日本語も強い）が無難。
   - **本命 `qwen3:4b-instruct-2507-q4_K_M`**（Q4_K_M、ダウンロード約2.5GB、実行時VRAM目安3GB前後）。
     全部GPUに乗り、文脈を広げても（KVキャッシュ増）余裕があり、音声会話（STT/TTS）や
     Minecraft身体と同居してもVRAMを圧迫しない。まずこれでアヤメを日常運用する。
   - **挑戦枠 `qwen3:8b`**（約5.2GB、重み約4.7GiB＋KV＋デスクトップ表示分で6GBにほぼ接する）。
     本体の `num_ctx` は2048に絞ってあるため載る可能性はあるが、少しでもはみ出すと
     一部がCPU実行になり、生成速度が数分の一まで落ちる（品質と速度のトレードオフ）。
     試す場合は `ollama ps` の PROCESSOR が `100% GPU` か必ず確認し、CPU混じりなら4bへ戻す。
   - 14B級（`qwen3:14b`、約9.3GB）は6GBには載らないので対象外。
   - 日本語特化の比較候補: Llama-3-ELYZA-JP-8B（Q4_K_M約4.9GB、8Bなので上と同じく6GBでは挑戦枠）。
     Ollama公式ライブラリには無く、
     `ollama pull hf.co/elyza/Llama-3-ELYZA-JP-8B-GGUF:Q4_K_M` で取得できるが、チャット形式が
     ずれる場合がありModelfileでの指定が要ることがある。2024年のモデルなので、まずQwen3で
     始めて、物足りなければ比べる順番がおすすめ。
   `ollama pull <モデル>` 後、`config.example.json` の `llm.model` を書き換えるか `IRIS_LLM_MODEL` で指定。
   VRAM容量の確認は `nvidia-smi`（Memory-Usageの右側）かタスクマネージャーのGPU欄で。
4. 起動確認: `ollama serve`（公式インストーラーなら常駐済み）→ `python3 -m iris_core.cli status` で `"available": true` → `chat` で一往復。
5. 常駐化の候補:
   - Linux: systemd user service（`ollama serve` と、将来のGateway接続プロセス）。
   - Windows（OS未確認のため前提として）: 公式 `OllamaSetup.exe` で入れるとタスクトレイ常駐＋
     ログイン時自動起動になる。モデル置き場は既定で `%USERPROFILE%\.ollama\models`
     （別ドライブへ移すなら環境変数 `OLLAMA_MODELS`）。Pythonは python.org 版で
     「Add python.exe to PATH」にチェック。日本語ユーザー名・空白入りパスで不具合が出たら、
     iris-core を `C:\iris-core` のような短い英字パスへ置く。初回起動時のファイアウォール
     確認は、同一PC内（localhost）で使うだけなら許可しなくてよい。`OLLAMA_HOST` を
     `0.0.0.0` にしてLANへ開けるのは、認証が無いので原則しない。
     本体はタスクスケジューラか、将来のGatewayプロセスをスタートアップ登録。
   - Discord Gateway / 音声は `docs/DISCORD_GATEWAY.md` / `docs/DISCORD_VOICE.md` の設計どおり、トークンはそのPCのOS秘密管理へ（コード・設定・Gitに書かない）。
6. 身体の接続順（推奨）: まず本体チャット → Minecraft相棒コマンドをアダプター経由に → Discord Gateway → 音声（STT/TTS）→ 操作用PC（許可リスト＋承認＋緊急停止つき）。

## 安全境界（設定とコードの両方）

- `config.example.json` / `config.local.json` の `safety`: 削除・外部送信・購入は承認必須、公開サーバーBot禁止、Steam自動操作禁止。
- コード側: `iris_core/agent.py` が承認必須アクションを分類し、LLMへ渡す前に止めて承認を求める。設定が欠けても安全側（承認必須）がデフォルト。
- 未接続の身体（Minecraft/Discord/操作用PC）への指示は実行せず「未接続」と返す。やったふりをしない。
