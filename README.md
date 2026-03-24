# Auto Short Video Generator 🎬

TikTok・YouTube Shorts・Instagram Reelsのバイラル投稿を**リサーチ→分析→台本生成→動画化→投稿まで全自動**で行うツール。

Claude AI（Anthropic）を使ってバイラルパターンを分析し、ヒットする動画を自動生成します。

## 機能

| ステップ | 内容 |
|---|---|
| 🔍 **リサーチ** | YouTube Shorts / TikTok / Instagram Reelsのトレンド動画を収集 |
| 🧠 **分析** | Claude AIがバイラルになった要素を分解（フック・感情トリガー・構成など） |
| 📝 **台本生成** | 分析結果をもとにClaudeが日本語台本を自動生成 |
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
ANTHROPIC_API_KEY=your_key     # 必須: Claude API
YOUTUBE_API_KEY=your_key       # YouTube リサーチ用
INSTAGRAM_USERNAME=your_user   # Instagram 投稿用
INSTAGRAM_PASSWORD=your_pass   # Instagram 投稿用
```

**APIキーの取得場所:**
- Anthropic: https://console.anthropic.com/
- YouTube Data API v3: https://console.cloud.google.com/
- YouTube OAuth: Google Cloud Console でOAuth 2.0クライアントIDを作成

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

# ドライラン（APIコール・動画生成なし）
python main.py run --dry-run
```

### 個別ステップ実行

```bash
# リサーチのみ
python main.py research --query "筋トレ" --output results.json

# 台本のみ生成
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

## 設定ファイル

`config.yaml` をコピーして `config.local.yaml` を作成し、カスタマイズできます:

```yaml
research:
  platforms:
    - youtube_shorts
    - instagram_reels

video:
  width: 1080
  height: 1920
  tts:
    language: "ja"
    speed: 1.2

pipeline:
  schedule: "0 9 * * *"   # 毎日9時
  videos_per_run: 3        # 1回3本生成
```

## BGM追加

`assets/bgm/` フォルダに `.mp3` または `.wav` ファイルを配置すると、
自動的にランダムでBGMが追加されます（著作権フリー音楽を使用してください）。

## フォント

日本語フォントが自動検出されますが、見つからない場合は
`assets/fonts/` に `.ttf` または `.otf` ファイルを配置してください。

推奨: [Noto Sans CJK JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP)

## ディレクトリ構成

```
auto-short-video-generator/
├── main.py              # CLIエントリーポイント
├── config.yaml          # 設定ファイル
├── requirements.txt     # 依存ライブラリ
├── src/
│   ├── models.py        # データモデル
│   ├── researcher.py    # バイラルコンテンツ収集
│   ├── analyzer.py      # Claude AIによる分析
│   ├── script_generator.py  # 台本生成
│   ├── video_creator.py # 動画生成
│   ├── poster.py        # SNS投稿
│   ├── pipeline.py      # パイプライン統括
│   └── utils.py         # ユーティリティ
├── output/
│   ├── scripts/         # 生成された台本JSON
│   ├── videos/          # 生成された動画MP4
│   └── logs/            # 実行ログ・投稿結果
├── assets/
│   ├── bgm/             # BGM音楽ファイル
│   └── fonts/           # フォントファイル
└── credentials/         # APIキー・認証情報（gitignore対象）
```

## TikTok について

TikTok の Content Posting API は公式申請制のため、現時点では手動投稿ガイドを表示します。
申請はこちら: https://developers.tiktok.com/products/content-posting-api/

## 注意事項

- 各プラットフォームの利用規約を遵守してください
- スパム・誤情報の生成には使用しないでください
- 著作権のある素材（音楽・映像）は使用しないでください
- API の利用制限（レート制限）に注意してください
