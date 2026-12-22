# Modular Avatar プレハブ雛形

アバター組み込みは Modular Avatar を使う（2026-12-21四季指示）。
設計の詳細は `../../PET_AYAME.md` の「アバター組み込みは Modular Avatar」節。

## フォルダ

- `Prefab/` — AyamePetGimmick プレハブ本体を置く
- `Animator/` — ギミック用アニメーター（MA Merge AnimatorでFXへ統合、Path Mode=Relative）
- `Menu/` — Expressions Menu資産（MA Menu Installer＋MA Menu Item）
- `ModelSlot/` — 四季のモデル差し替え口。プレハブ内の `ModelRoot` 配下へ入れる
- `parameters.json` — MA Parameters 定義（名前・型・同期・初期値）

## プレハブ階層

```
AyamePetGimmick (Prefab Root: MA Parameters / MA Merge Animator / MA Menu Installer)
  ├─ ChestProxy (MA Bone Proxy, Target: Chest等)
  │    └─ FollowTarget
  ├─ AyamePetRoot (VRCParentConstraint, Source: FollowTarget)
  │    ├─ ModelRoot        ← モデル差し替え口
  │    └─ AyameCamPivot → AyameCamera (Camera + RenderTexture)
  └─ DesktopView (フルスクリーンCanvas)
```

## 注意

- OSCパラメータ（AyameCamYaw/Pitch, AyamePetMode）に Internal / Auto rename を付けない。
- AyameCamYaw/Pitch は Float＋Syncedオフ。Animator OnlyにするとOSCから届かない。
- アニメーション対象は AyamePetRoot / AyameCamPivot / ModelRoot まで。モデル内部に依存しない。
