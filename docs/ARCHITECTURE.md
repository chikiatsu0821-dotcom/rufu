# アーキテクチャ

## レイヤー

```
editai/ui  (PySide6: 画面・ダイアログ・バックグラウンド実行)
   │  呼び出し（一方向）
   ▼
editai/core, video, audio, database, ...  (Qt非依存のロジック。単体テスト可能)
   │
   ▼
外部ツール: ffprobe / ffmpeg / (Ollama, faster-whisper: Phase 4〜)
```

- ロジック層は Qt に依存しない。UI はロジックを呼び出し、結果を表示する。
- 重い処理（ffprobe、環境チェック、将来の分析・AI）は `ui/workers.run_in_background` でスレッドプール実行。
  結果コールバックは UI スレッドで実行され、呼び出し元ウィジェットが破棄済みならスキップされる。
- SQLite 接続はスレッドを跨がない（DB 書き込みは UI スレッドのみ）。

## モジュール

| モジュール | 役割 |
|---|---|
| `app` | エントリポイント、ロギング、`--check-env` |
| `core` | 設定・アプリDB（`config`）、パス検証、環境チェック、プロジェクト管理 |
| `database` | プロジェクトDBのスキーマとマイグレーション |
| `video` | ffprobe によるメディア情報 |
| `timeline` | 非破壊タイムライン（`model`）、編集操作（`ops`）、Undo/Redo（`session`） |
| `render` | タイムライン → FFmpeg 書き出し（映像・音声ミックス・演出・字幕焼き込み・BGM自動音量低下・音声のみ） |
| `audio` | 音声のデコード/キャッシュ、トラックの役割推定、音声チェック（重複・音割れ・音量差） |
| `multicam` | 複数視点のデータ・タイムライン操作・自動同期・視点切り替え提案 |
| `ai` | 編集プラン（Pydantic）、提案の適用（ホワイトリスト）、Ollama クライアント、負荷管理、AI Director |
| `subtitles` | 字幕データ・操作・SRT・ASS・話者識別・文字起こし（faster-whisper） |
| `analysis` | 特徴量（声・ゲーム音・画面変化）、カット候補と自然さ、見どころ、テンポ |
| `effects` | 演出データと FFmpeg フィルタ |
| `sounds` | 音源ライブラリ、配置、効果音の提案 |
| `templates` | 5階層テンプレート（保存・版管理・プリセット）と適用 |
| `quality` | 品質チェックと承認制の修正（ホワイトリスト） |
| `capcut` | 受け渡しパッケージ、プロジェクトの読み取り専用確認 |
| `ui` | 画面（pages）、タイムライン部品、プレビュー、提案一覧、品質パネル、バックグラウンド実行 |

### 時間に結びついたデータ

字幕・演出・複数視点の設定・編集スタイルは `Timeline.meta` に入れ、タイムラインと一緒に Undo/Redo される。
範囲を詰めて削除したときは `timeline.ops.RANGE_DELETE_HOOKS` で字幕・演出の時間も移動・短縮される。

### 提案の流れ（AI・分析・品質・音声チェック共通）

```
分析 / AI(JSON) → Pydantic検証 → タイムラインと照合（存在しない名前・範囲外は「使えない」）
  → Proposal（理由・推奨度・自然さ・警告・作成時のタイムライン指紋） → 一覧で確認
  → ユーザーが承認 → ai.apply のホワイトリスト操作 → 1回のUndoで戻せる
```
- 提案はタイムライン指紋（`Timeline.fingerprint`）を持ち、手動編集後の古い提案は適用を拒否（時間ずれ防止）。
- 提案のカットを適用したときは、残りの提案の時間を自動で補正する。

## データ保存

```
%LOCALAPPDATA%\EditAI\            (EDITAI_HOME で変更可)
  app.sqlite                      設定 / 最近のプロジェクト / AI提案の採用・却下履歴
  library.sqlite                  音源ライブラリ（ファイルは参照のみ）
  templates.sqlite                テンプレート（版管理あり）
  models\whisper\                 文字起こしモデル（ユーザーが許可した場合のみダウンロード）
  logs\edit-ai.log
  projects\<名前>-<8桁ID>\
    project.sqlite                編集データ（WAL モード）
    backups\project-*.sqlite      自動保存スナップショット（SQLite backup API、世代数は設定）
    cache\                        再生成可能なデータ（音声の解析結果など。上限を超えると古い順に削除）
    .lock                         開いている間存在。残っていれば前回異常終了
```

### project.sqlite（schema v1）

- `meta(key, value)` — id, name, created_at, app_version
- `media(id, path UNIQUE, file_name, kind, size_bytes, mtime_ns, duration, info_json, label, added_at)`
  - `path` は元ファイルの絶対パス（参照のみ）
  - `size_bytes` と `mtime_ns` で「欠落」「変更」を検出
  - `info_json` は `MediaInfo`（Pydantic）
- `project_state(key, value_json, updated_at)` — UI状態などの汎用保存（自動保存でフラッシュ）

スキーマ変更は `PRAGMA user_version` によるマイグレーション。新しいバージョンで作られたプロジェクトは開かない（データ保護）。

## 保存とバックアップの流れ

1. 素材の追加・削除・再リンク → 即座に SQLite へコミット
2. 汎用状態（`set_state`）→ メモリに保持し、自動保存（既定60秒）または手動保存で書き込み
3. 自動保存時、前回スナップショット以降に変更があればバックアップを作成し、古いものを削除
4. 復元: 現在の DB を `project.before-restore-*.sqlite` として残してから差し替え

## 安全設計

- `core.paths.validate_media_path`: 空・NUL文字・存在しない・ディレクトリ・未対応拡張子を拒否
- `core.project.delete_project_folder`: プロジェクトの印（project.sqlite）があり、想定外のファイルが無い場合のみ削除
- サブプロセス（ffprobe 等）は引数リストで実行（シェル不使用）、Windows ではコンソール非表示
- ネットワークアクセスは `localhost` の Ollama 確認のみ
