# CLAUDE.md — Edit AI 開発ルール

Windows 向け AI 動画編集支援アプリ「Edit AI」。Python 3.12 + PySide6。CapCut を主要な編集先とする。

## 最優先事項（この順）

1. 不自然な編集を防ぐ 2. 飽きさせないテンポ 3. 自然な会話・映像のつながり 4. 複数視点の適切な使い分け
5. 手動編集の自由度 6. 分かりやすさ 7. 安定性 8. AIによる効率化

テンポと自然さが衝突したら **自然さを優先**。カット数を増やすこと自体を目的にしない。

## 絶対に守ること

- **元の動画・音声ファイルを変更・移動・削除しない**（参照のみ。非破壊編集）
- **AIの出力を直接実行しない**。AIは構造化JSONの編集プランを返し、Pydanticで検証し、ユーザー承認後に適用する
- AIに任意の Python コード・シェルコマンドを実行させない
- ユーザー承認なしに破壊的変更（削除・上書き）をしない
- 外部へデータを送信しない。完成アプリの通常利用に有料API（Claude API等）を必須にしない
- インターネットから無断で音源・モデルをダウンロードしない
- 存在しないAIモデル名・タグを指定しない（導入時に公式で確認する）
- 音声トラックの役割（マイク/Discord/ゲーム音）を**トラック順だけで断定しない**。ユーザー確認を必須にする
- CapCut の公開APIがあると仮定しない。プロジェクトファイルへの書き込みは互換性・安全性確認まで無効
- 不明な処理は安全側に倒す。UIスレッドをブロックしない（重い処理は `editai.ui.workers.run_in_background` / `run_with_progress`）
- AI・分析・品質の変更は必ず Proposal 経由（`ai.apply` / `quality.check.FIXES` のホワイトリスト）で、ユーザー承認後に `ctx.edit` で適用する
- 時間に結びつくデータを `Timeline.meta` に追加したら `RANGE_DELETE_HOOKS` に登録する
- CapCut プロジェクトへの書き込み（`capcut.project_reader.WRITE_ENABLED`）を勝手に有効にしない

## 事前にユーザー確認が必要な操作

有料サービス導入 / データ削除 / 元ファイル変更 / CapCut プロジェクトへの書き込み / 大幅なUI変更 / 既存機能の破壊的変更

## 開発の進め方

- Phase 0〜11 は実装・自動テスト済み。Windows 実機での確認が残っている（docs/DEVELOPMENT_STATUS.md）
- 各フェーズ: 実装 → テスト → 不具合修正 → 動作確認 → ドキュメント更新
- 動作確認していない機能を完成扱いにしない。未実装は画面上・ドキュメント上で明示する
- 重要な仕様が不明なときは勝手に決めず、影響を説明して確認する
- 設計判断は docs/DECISIONS.md に追記する

## コマンド

```bash
python -m editai                 # 起動
python -m editai --check-env     # 環境チェック
python -m pytest -q              # テスト（FFmpeg があれば合成メディアで結合テスト）
python -m pyflakes editai tests  # 簡易lint
```

## 構成

`editai/` 配下を機能ごとに分割（詳細は docs/ARCHITECTURE.md）。
UI（`editai/ui`）からロジック（`core`, `video`, `database` …）を呼ぶ一方向依存。ロジック側は Qt に依存させない（単体テスト可能に保つ）。

## コード規約

- 型ヒント必須、データモデルは Pydantic
- ユーザー向け文言は日本語・専門用語を避ける
- SQLite スキーマ変更は `editai/database/project_db.py` のマイグレーションに追加（`PRAGMA user_version`）
- Windows 固有処理（パス・サブプロセスのウィンドウ非表示など）に注意
