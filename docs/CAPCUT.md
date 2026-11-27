# CapCut 連携

## 方針

- CapCut に公開APIがあるとは仮定しない。
- 主な受け渡しは **ファイル**（動画・個別音声WAV・SRT・編集点CSV）。
- CapCut のプロジェクトファイルは **読み取りのみ**。書き込みは `editai/capcut/project_reader.py` の `WRITE_ENABLED = False` で無効化しており、
  実ファイルでの形式・互換性・安全性の確認が終わるまで有効にしない（有効化の前にユーザーの確認が必要）。
- GUI自動操作（クリック・キー入力）は実装していない。

## 受け渡しパッケージ（動画編集 →「CapCut用に書き出し」）

| ファイル | 内容 |
|---|---|
| `01_video.mp4` | 編集済みの映像＋全音声ミックス（演出・字幕焼き込みは選択） |
| `02_video_noaudio.mp4` | 音声なしの映像 |
| `audio/NN_<種類>.wav` | 声・ゲーム音・BGM・効果音（またはトラックごと）。**すべて動画と同じ長さで0秒から始まる** ので、CapCut で全部 0 秒に置けばタイミングがそろう |
| `subtitles.srt` / `subtitles_speaker.srt` | 字幕（話者名付き版あり） |
| `markers.csv` | 編集点・視点切り替え・字幕の時刻 |
| `README_CapCut.txt` | 読み込み手順 |

書き出し先は**空の新しいフォルダ**のみ（上書き防止）。元素材のフォルダには書き出さない。

## プロジェクト読み取りの前提（未検証）

以下は一般に知られている `draft_content.json` の構造を想定したもの。**実際の CapCut の各バージョンで確認が必要。**

- 時間はマイクロ秒（`target_timerange.start/duration`, `source_timerange`）
- `tracks[].type`: video / audio / text ...、`tracks[].segments[].material_id`
- `materials.videos[] / audios[]`: `id`, `path`、`materials.texts[]`: `content`（新しい版は中にJSON）, `font_name`
- `materials.material_animations[]`
- バージョン: `last_modified_platform.app_version` など

新しいバージョンではプロジェクトファイルが暗号化されている可能性があり、その場合は「未対応」と表示して処理を止める。

## 互換性表

| CapCut バージョン | 読み取り | 書き込み | 確認日 |
|---|---|---|---|
| （未確認） | 未検証 | 無効 | - |

確認できたバージョンは `VERIFIED_VERSIONS` とこの表に追記する。

## テスト済みの項目（模擬データ）

空のプロジェクト / 動画 / 音声 / テキスト / フォント / アニメーション / クリップ分割 / クリップ移動 / 複数音声トラック / 暗号化・不明形式 / 読み取りでファイルが変わらないこと / 書き込みが無効であること
