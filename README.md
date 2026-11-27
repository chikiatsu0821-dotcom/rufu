# Edit AI

Edit AI は、AIを活用して動画編集を効率化する Windows 向けデスクトップアプリです。
**AIが提案し、ユーザーが確認・修正・承認して反映する**ことを基本とし、CapCut を主な編集先として想定しています。

> 現在のバージョン: **0.2.0（Phase 0〜11 を実装・自動テスト済み / Windows 実機での確認は未実施）**
> 状況の詳細と未確認事項は [docs/DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md) を参照してください。

## できること

| 画面 | 主な機能 |
|---|---|
| ホーム / プロジェクト一覧 | 作成・開く・削除（確認付き）・バックアップ復元・環境チェック・CapCutプロジェクトの確認（読み取りのみ） |
| 動画編集 | 素材の読み込み、プレビュー、タイムライン（分割・削除・範囲を詰めて削除・移動・トリミング・結合）、Undo/Redo、編集履歴、**動画を分析**（自然なカット候補・見どころ・テンポ）、**音声チェック**、**品質チェック**、書き出し、**CapCut用に書き出し** |
| 複数視点編集 | 1人1ファイル・音声トラック（マイク/Discord/ゲーム音）の割り当て、**自動同期**（確信度・ズレ検出）、全視点の同時プレビュー、視点切り替え（数字キー）、**AIで視点を提案**、ミキサー |
| 字幕スタジオ | 文字起こし（faster-whisper）、話者判定、字幕の編集・一括修正、SRT入出力、テロップデザイン |
| 演出スタジオ | ズーム・揺れ・フラッシュ・フェード・停止・トランジション・強調枠、演出の提案、範囲プレビュー |
| 音源ライブラリ | PC内のBGM・効果音の登録、カテゴリ・タグ・お気に入り・ライセンス、試聴、配置、効果音の提案 |
| テンプレート | 素材・テロップ・演出・演出セット・編集スタイル（初期プリセット4種）、版管理 |
| AIアシスタント | 「もっとテンポよくして」などの相談 → 提案（このPCのOllamaのみ・外部送信なし） |
| 設定 | 保存先・自動保存・動作モード・Ollama・キャッシュ上限・AI提案の履歴の確認/リセット |

**AIや分析は提案だけを行い、あなたが確認して適用するまで何も変わりません。** 適用した提案は「元に戻す」で取り消せます。
元の動画・音声ファイル、CapCut のプロジェクトは変更しません。

## 必要なもの

| 項目 | 必須 | 備考 |
|---|---|---|
| Windows 11 | ○ | 開発・テストは Linux でも実行可能 |
| Python 3.12 | ○ | |
| FFmpeg（ffmpeg / ffprobe） | ○ | 素材の読み込みに必要 |
| Ollama | AI機能を使う場合 | ローカルAI（モデルは自分で導入。ライセンスを確認） |
| faster-whisper のモデル | 文字起こしを使う場合 | 初回使用時に確認のうえダウンロード |
| NVIDIA GPU | 推奨 | 想定: RTX 4060 Ti 8GB |

## セットアップ（Windows）

```powershell
git clone <this repo>
cd rufu
powershell -ExecutionPolicy Bypass -File scripts\setup_dev.ps1
```

起動:

```powershell
.\.venv\Scripts\python -m editai
# 環境チェックのみ
.\.venv\Scripts\python -m editai --check-env
```

## セットアップ（Linux / 開発用）

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m editai
.venv/bin/python -m pytest -q
```

ヘッドレス環境では `QT_QPA_PLATFORM=offscreen` を指定してください（テストでは自動設定）。

## データの保存場所

- アプリデータ: `%LOCALAPPDATA%\EditAI`（環境変数 `EDITAI_HOME` で変更可）
- プロジェクト: 既定は `%LOCALAPPDATA%\EditAI\projects\<名前>-<ID>\`（設定画面で変更可）
- ログ: `%LOCALAPPDATA%\EditAI\logs\edit-ai.log`

外部サービスへのデータ送信は行いません。

## ドキュメント

- [CLAUDE.md](CLAUDE.md) — 開発ルール（AI開発支援向け）
- [docs/DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md) — 実装状況・テスト結果・次の作業
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 構成
- [docs/DECISIONS.md](docs/DECISIONS.md) — 設計判断の記録
- [docs/TEST_PLAN.md](docs/TEST_PLAN.md) — テスト計画
- [docs/LICENSES.md](docs/LICENSES.md) — 依存ソフトウェアのライセンス
- [docs/CAPCUT.md](docs/CAPCUT.md) — CapCut 連携の方針と互換性
