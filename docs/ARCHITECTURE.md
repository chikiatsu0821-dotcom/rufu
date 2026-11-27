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

## モジュール（現状と予定）

| モジュール | 状態 | 役割 |
|---|---|---|
| `app` | 実装済 | エントリポイント、ロギング、`--check-env` |
| `core` | 一部実装 | 設定（`config`）、パス検証（`paths`）、環境チェック（`env_check`）、プロジェクト（`project`） |
| `database` | 一部実装 | プロジェクトDBスキーマとマイグレーション（`project_db`） |
| `video` | 一部実装 | ffprobe によるメディア情報（`probe`） |
| `ui` | 一部実装 | テーマ、メインウィンドウ、各画面、ワーカー |
| `timeline` | Phase 2 | 非破壊タイムラインモデル、Undo/Redo コマンド |
| `multicam` | Phase 3 / 7 | 複数視点の同期・視点切り替え |
| `audio` | Phase 3 / 8 | トラック割り当て、波形、重複検出 |
| `ai` | Phase 4 | Ollama 連携、編集プラン（JSON → Pydantic 検証）、リソース監視 |
| `subtitles` | Phase 5 | 文字起こし、字幕、SRT |
| `effects` | Phase 8 | 演出 |
| `templates` | Phase 9 | テンプレート・編集スタイル |
| `quality` | Phase 9 | 品質チェック |
| `capcut` | Phase 10 | SRT・素材出力、プロジェクト読み取り検証 |

未着手のモジュールは、空のパッケージを先に作らず、実装するフェーズで追加する。

## データ保存

```
%LOCALAPPDATA%\EditAI\            (EDITAI_HOME で変更可)
  app.sqlite                      設定 / 最近のプロジェクト
  logs\edit-ai.log
  projects\<名前>-<8桁ID>\
    project.sqlite                編集データ（WAL モード）
    backups\project-*.sqlite      自動保存スナップショット（SQLite backup API、世代数は設定）
    cache\                        再生成可能なデータ（Phase 2〜：サムネイル・波形など）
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
