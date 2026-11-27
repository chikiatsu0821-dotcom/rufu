# Edit AI

Edit AI は、AIを活用して動画編集を効率化する Windows 向けデスクトップアプリです。
**AIが提案し、ユーザーが確認・修正・承認して反映する**ことを基本とし、CapCut を主な編集先として想定しています。

> 現在のバージョン: **0.1.0（Phase 0〜1：アプリ基盤）**
> 使える機能と未実装の機能は [docs/DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md) を参照してください。

## 現在できること（Phase 1）

- アプリの起動（黒基調のUI、10画面のナビゲーション）
- プロジェクトの作成・一覧・開く・一覧から外す・削除（確認付き）
- 動画・音声の読み込み（MP4 / MOV / MKV / AVI / WAV / MP3 / M4A / FLAC / OGG）
  - ドラッグ＆ドロップ対応、選択順を保持
  - FFmpeg（ffprobe）で長さ・解像度・フレームレート・コーデック・**音声トラック数**・チャンネル数・サンプリングレートを取得
  - 1ファイル内の複数音声トラック（例：マイク / Discord / ゲーム音）を個別に認識
- 元ファイルは**読み取り専用**（参照のみ。変更・移動・削除しません）
- 素材の欠落・変更の検出と、場所の再指定（再リンク）
- 自動保存（間隔は設定可能）とバックアップの世代管理・復元
- 異常終了の検出
- 環境チェック（Python / CPU / RAM / GPU・VRAM / FFmpeg / Ollama）
- 標準モード / 詳細モードの切り替え

プレビュー再生・タイムライン編集・Undo/Redo は **Phase 2** で実装予定です（画面上も「未実装」と表示されます）。

## 必要なもの

| 項目 | 必須 | 備考 |
|---|---|---|
| Windows 11 | ○ | 開発・テストは Linux でも実行可能 |
| Python 3.12 | ○ | |
| FFmpeg（ffmpeg / ffprobe） | ○ | 素材の読み込みに必要 |
| Ollama | Phase 4〜 | ローカルAI |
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
