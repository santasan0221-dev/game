# Auto Short Video Generator 🎬

TikTok・YouTube Shorts・Instagram Reelsのバイラル投稿を**リサーチ→分析→台本生成→動画化→投稿まで全自動**で行うツール。

**Google Gemini API（無料枠あり）**を使ってバイラルパターンを分析し、ヒットする動画を自動生成します。

## 料金について

| API | 無料枠 | 用途 |
|---|---|---|
| **Gemini 2.0 Flash** | 1日1,500回・15回/分 | 分析・台本生成（**無料**） |
| **YouTube Data API v3** | 1日10,000ユニット | リサーチ（**無料**） |
| **YouTube 投稿** | 無料 | OAuth認証のみ必要 |
| **Instagram 投稿** | 無料 | アカウントのみ必要 |

> 1日3本生成しても余裕で無料枠内に収まります。

## 機能

| ステップ | 内容 |
|---|---|
| 🔍 **リサーチ** | YouTube Shorts / TikTok / Instagram Reelsのトレンド動画を収集 |
| 🧠 **分析** | Gemini AIがバイラルになった要素を分解（フック・感情トリガー・構成） |
| 📝 **台本生成** | 分析結果をもとにGeminiが日本語台本を自動生成 |
| 🎥 **動画生成** | TTS音声+テキスト+グラデーション背景で縦型動画（9:16）を自動生成 |
| 📤 **自動投稿** | YouTube Shorts・Instagram Reelsに自動投稿 |

## セットアップ

### 1. インストール

```bash
pip install -r requirements.txt
```

### 2. 初期設定

```bash
python main.py setup
```

### 3. APIキーの設定

`.env` ファイルを編集:

```env
GEMINI_API_KEY=your_key         # 必須・無料: https://aistudio.google.com/app/apikey
YOUTUBE_API_KEY=your_key        # YouTube リサーチ用（任意）
INSTAGRAM_USERNAME=your_user    # Instagram 投稿用（任意）
INSTAGRAM_PASSWORD=your_pass    # Instagram 投稿用（任意）
```

**Gemini APIキー取得手順:**
1. https://aistudio.google.com/app/apikey にアクセス
2. 「Create API key」をクリック
3. 発行されたキーを `.env` に貼り付け

### 4. YouTube OAuth 設定（投稿する場合）

1. [Google Cloud Console](https://console.cloud.google.com/) でプロジェクト作成
2. YouTube Data API v3 を有効化
3. OAuth 2.0 クライアントID（デスクトップアプリ）を作成
4. JSONファイルを `credentials/youtube_oauth.json` に配置

## 使い方

### 全自動実行（推奨）

```bash
# テーマ自動選択で実行
python main.py run

# テーマを指定
python main.py run --theme "睡眠改善の方法"

# ジャンル指定 + 3本生成
python main.py run --genre "健康・美容" --count 3

# 投稿なし（動画生成のみ）
python main.py run --no-post

# ドライラン（台本確認のみ・動画生成なし）
python main.py run --dry-run
```

### 個別ステップ実行

```bash
# リサーチのみ
python main.py research --query "筋トレ" --output results.json

# 台本のみ生成してプレビュー
python main.py script --theme "朝活のコツ" --preview

# 台本から動画生成
python main.py render output/scripts/20240101_朝活のコツ.json

# 既存動画を投稿
python main.py post output/videos/my_video.mp4 --platforms youtube instagram
```

### 定期実行（スケジューラー）

```bash
# 毎日自動実行（config.yamlのschedule設定に従う）
python main.py schedule
```

## 設定ファイル（config.yaml）

```yaml
gemini:
  model: "gemini-2.0-flash"      # 無料枠最大
  # model: "gemini-1.5-pro"      # より高品質（無料50回/日）
  temperature: 0.8

pipeline:
  schedule: "0 9 * * *"          # 毎日9時
  videos_per_run: 3              # 1回3本生成
```

## モデル選択ガイド

| モデル | 無料枠/日 | 品質 | 推奨用途 |
|---|---|---|---|
| `gemini-2.0-flash` | 1,500回 | 高い | **日常運用（推奨）** |
| `gemini-2.0-flash-lite` | さらに多い | 標準 | 大量生成 |
| `gemini-1.5-pro` | 50回 | 最高 | 品質重視 |

## BGM追加

`assets/bgm/` に `.mp3` または `.wav` を置くと自動でBGMが追加されます。
著作権フリー音楽を使用してください（例: [Pixabay Music](https://pixabay.com/music/)）。

## フォント

日本語フォントが自動検出されます。見つからない場合は `assets/fonts/` に配置してください。
推奨: [Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP)

## ディレクトリ構成

```
auto-short-video-generator/
├── main.py              # CLIエントリーポイント
├── config.yaml          # 設定ファイル
├── requirements.txt
├── src/
│   ├── models.py        # データモデル
│   ├── researcher.py    # バイラルコンテンツ収集
│   ├── analyzer.py      # Gemini AIによる分析
│   ├── script_generator.py  # 台本生成
│   ├── video_creator.py # 動画生成（moviepy + gTTS）
│   ├── poster.py        # SNS投稿
│   ├── pipeline.py      # パイプライン統括
│   └── utils.py
├── output/
│   ├── scripts/         # 生成された台本JSON
│   ├── videos/          # 生成された動画MP4
│   └── logs/
├── assets/
│   ├── bgm/             # BGM（任意）
│   └── fonts/           # フォント（任意）
└── credentials/         # 認証情報（gitignore対象）
```

## TikTok について

TikTok の Content Posting API は公式申請制のため、手動投稿ガイドを表示します。
申請: https://developers.tiktok.com/products/content-posting-api/

## 注意事項

- 各プラットフォームの利用規約を遵守してください
- スパム・誤情報の生成には使用しないでください
- 著作権のある素材（音楽・映像）は使用しないでください
