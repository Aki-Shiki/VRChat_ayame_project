# アヤメ ペットモデル試作

VRChatペットギミック用、アヤメ（イリス・オートマトン）のちびペットモデル。
設計は `../PET_AYAME.md` を参照。

## ファイル

- `AyamePet.fbx` — Unity組み込み用（テクスチャ埋め込み済み、名前板 `nameplate.png`）
- `ayame-pet.blend` — Blender元ファイル（生成スクリプト `make_pet.py`）
- `ayame-pet-preview.png` / `ayame-pet-front.png` — プレビュー（斜め／正面）
- `nameplate.png` — 名前板テクスチャ単体（Unityで差し替え用）

## 仕様（実測）

- 全高 **0.31 m**（ホバーリング下端〜アンテナランプ上端）。横幅は名前板込みで約0.18 m
- 原点はペット下端中央（ホバーリングの中心下）。Blenderでは正面が -Y、FBXは
  Forward -Z / Up Y で書き出し済み（Unityで正面が +Z を向く想定）
- **7,642 三角形**、メッシュ38個（パーツごとに分割。表情・ランプ等の
  アニメーション差し替えがしやすい代わりに、ドローコールは多め。気になる場合は
  Unity側で静的パーツを結合する）
- 見た目: 薄紫の髪＋紫の瞳、紺のドレス＋白エプロン（Minecraftスキンと同系統）、
  頭にアイリスの花、胸に光るコア、「アヤメ」名前板＋アンテナランプで
  AIの相棒だと分かる形。足はなくドレス裾＋ホバーリングで浮遊する想定

## Unity組み込み手順メモ（Modular Avatar方式、2026-12-21更新）

四季の指示で、アバター組み込みは **Modular Avatar（MA）** を使う。
モデルは四季が用意し、ミニマップも四季担当。ここの試作モデルは
サイズ感・名前板の参考用。詳細設計は `../PET_AYAME.md`、
プレハブ雛形とパラメータ定義は `modular-avatar/` を参照。

1. **MA導入**: ALCOM推奨（VCCも可）。VPMリポジトリ
   `https://vpm.nadena.dev/vpm.json` を追加し、プロジェクトへ
   Modular Avatarを入れる（NDMFは依存で一緒に入る）。
   プレリリース版はVCCの依存解決バグのためALCOMを使う。
2. **プレハブ構成**: `AyamePetGimmick` ルートに MA Parameters /
   MA Merge Animator / MA Menu Installer を集約する。
   - `ChestProxy`（MA Bone Proxy、TargetはChest等）→ `FollowTarget`
   - `AyamePetRoot`（VRCParentConstraint、SourceはFollowTarget、
     Smoothing少し、Freeze To World切替）→ `ModelRoot`（モデル差し替え口）
     と `AyameCamPivot`（カメラ）
   - `DesktopView`（フルスクリーンCanvas、ボーン配下に入れない）
3. **アニメーター**: MA Merge AnimatorでFXへ統合。Layer Type=FX、
   Path Mode=Relative、`delete attached animator` と
   `match avatar write defaults` を有効化。カメラピボットの
   ヨー±180°／ピッチ±60°ブレンドツリーと、`AyamePetMode` による
   Freeze To World切替を作る。アニメーション対象は
   `AyamePetRoot`／`AyameCamPivot`／`ModelRoot` までとし、
   モデル内部のパーツ名に依存しない。
4. **パラメータ**（MA Parameters、定義は `modular-avatar/parameters.json`）:
   - `AyameCamYaw` / `AyameCamPitch`: Float、Syncedオフ、Savedオフ。
     **Internal／Auto renameを付けない**（名前が変わるとOSCで届かない）。
     Animator Onlyにもしない（Expression Parametersに無いとOSC到達しない）
   - `AyamePetMode`: Int、Syncedオン（0=追従／1=先行固定／2=帰還）
   - 任意: `AyamePetVisible`（Bool、Syncedオン）、`AyameViewOn`（Bool、Syncedオフ）
5. **メニュー**: MA Menu Installer＋MA Menu Itemで「アヤメ」サブメニューを
   追加（表示切替、モード、デスクトップ表示）。挿入先はSelect Menuで選ぶ。
6. **確認**: プレハブをアバターへドラッグ＆ドロップし、Play Modeで
   統合結果を確認。OSCを有効化し、連携アプリから
   `/avatar/parameters/AyameCamYaw` 等を送ってカメラが回るか、
   VR実機でデスクトップ表示とfpsを確認する。

注意: MAはビルド時に非破壊で統合するので、アバター本体のアセットは
書き換わらない。VRCFury併用時はバージョン相性を確認する。
同名パラメータの衝突にも注意（`Ayame`接頭辞で回避）。

## まだできていないこと

- Unity実機でのMAプレハブ組み込み・表示確認（四季のPCが必要）。モデルは四季用意、ミニマップも四季担当
- 表情差分（目・口の差し替え）、話すときの口パク、ランプ点滅アニメーション
- パーツ結合による軽量化（現状7.6k三角形・38メッシュ）
