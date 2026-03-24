"""
Poster Module
生成した動画をSNSプラットフォームに自動投稿するモジュール。
YouTube Shorts / Instagram Reels に対応。
"""
import logging
import os
import time
from pathlib import Path
from typing import Optional
from datetime import datetime

from .models import VideoFile, PostResult, Platform

logger = logging.getLogger("auto_video")


class YouTubePoster:
    """YouTube Shorts への投稿"""

    SCOPES = [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube",
    ]

    def __init__(self, config: dict):
        self.config = config
        self._youtube = None

    def _get_client(self):
        """YouTube API クライアントを初期化"""
        if self._youtube is not None:
            return self._youtube

        try:
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from google.auth.transport.requests import Request
            from googleapiclient.discovery import build

            token_file = self.config.get("token_file", "credentials/youtube_token.json")
            creds_file = self.config.get("credentials_file", "credentials/youtube_oauth.json")

            creds = None
            if os.path.exists(token_file):
                creds = Credentials.from_authorized_user_file(token_file, self.SCOPES)

            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    creds.refresh(Request())
                else:
                    if not os.path.exists(creds_file):
                        raise FileNotFoundError(
                            f"YouTube OAuth認証ファイルが見つかりません: {creds_file}\n"
                            "Google Cloud Console で OAuth 2.0 クライアントIDを作成してください。"
                        )
                    flow = InstalledAppFlow.from_client_secrets_file(creds_file, self.SCOPES)
                    creds = flow.run_local_server(port=0)

                Path(token_file).parent.mkdir(parents=True, exist_ok=True)
                with open(token_file, "w") as f:
                    f.write(creds.to_json())

            self._youtube = build("youtube", "v3", credentials=creds)
            return self._youtube

        except ImportError:
            logger.error("google-api-python-client がインストールされていません")
            raise
        except Exception as e:
            logger.error(f"YouTube クライアント初期化エラー: {e}")
            raise

    def post(self, video_file: VideoFile) -> PostResult:
        """動画を YouTube Shorts に投稿"""
        script = video_file.script
        logger.info(f"YouTube に投稿中: 「{script.title}」")

        try:
            youtube = self._get_client()
            from googleapiclient.http import MediaFileUpload

            # 動画メタデータ
            tags = list(set(
                script.hashtags +
                self.config.get("default_tags", []) +
                ["shorts", "Shorts"]
            ))

            description = self._build_description(script)

            body = {
                "snippet": {
                    "title": script.title[:100],
                    "description": description,
                    "tags": tags[:500],
                    "categoryId": self.config.get("default_category", "22"),
                    "defaultLanguage": "ja",
                },
                "status": {
                    "privacyStatus": self.config.get("privacy", "public"),
                    "selfDeclaredMadeForKids": False,
                },
            }

            # 動画ファイルアップロード
            media = MediaFileUpload(
                video_file.video_path,
                chunksize=-1,
                resumable=True,
                mimetype="video/mp4",
            )

            request = youtube.videos().insert(
                part=",".join(body.keys()),
                body=body,
                media_body=media,
            )

            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    logger.debug(f"アップロード進捗: {int(status.progress() * 100)}%")

            video_id = response.get("id", "")
            url = f"https://www.youtube.com/shorts/{video_id}"
            logger.info(f"YouTube投稿成功: {url}")

            return PostResult(
                platform=Platform.YOUTUBE_SHORTS,
                post_id=video_id,
                url=url,
            )

        except Exception as e:
            logger.error(f"YouTube投稿エラー: {e}")
            return PostResult(
                platform=Platform.YOUTUBE_SHORTS,
                post_id="",
                url="",
                success=False,
                error=str(e),
            )

    def _build_description(self, script) -> str:
        """YouTube 動画説明文を構築"""
        hashtag_str = " ".join(f"#{h}" for h in script.hashtags)
        return f"""{script.narration_text[:500]}

---
{hashtag_str}

#shorts #ショート #{script.genre.replace('・', '')}
"""


class InstagramPoster:
    """Instagram Reels への投稿"""

    def __init__(self, config: dict):
        self.config = config
        self._client = None

    def _get_client(self):
        """Instagram クライアントを初期化"""
        if self._client is not None:
            return self._client

        try:
            from instagrapi import Client
            cl = Client()

            # セッションファイルがあれば再利用
            session_file = "credentials/instagram_session.json"
            if os.path.exists(session_file):
                try:
                    cl.load_settings(session_file)
                    cl.login(
                        self.config.get("username", ""),
                        self.config.get("password", ""),
                    )
                    self._client = cl
                    return cl
                except Exception:
                    pass

            cl.login(
                self.config.get("username", ""),
                self.config.get("password", ""),
            )
            Path("credentials").mkdir(exist_ok=True)
            cl.dump_settings(session_file)
            self._client = cl
            return cl

        except ImportError:
            logger.error("instagrapi がインストールされていません")
            raise
        except Exception as e:
            logger.error(f"Instagram クライアント初期化エラー: {e}")
            raise

    def post(self, video_file: VideoFile) -> PostResult:
        """動画を Instagram Reels に投稿"""
        script = video_file.script
        logger.info(f"Instagram に投稿中: 「{script.title}」")

        try:
            client = self._get_client()

            caption = self._build_caption(script)
            thumbnail = video_file.thumbnail_path

            media = client.clip_upload(
                path=video_file.video_path,
                caption=caption,
                thumbnail=thumbnail,
            )

            post_id = str(media.pk)
            url = f"https://www.instagram.com/reel/{media.code}/"
            logger.info(f"Instagram投稿成功: {url}")

            return PostResult(
                platform=Platform.INSTAGRAM_REELS,
                post_id=post_id,
                url=url,
            )

        except Exception as e:
            logger.error(f"Instagram投稿エラー: {e}")
            return PostResult(
                platform=Platform.INSTAGRAM_REELS,
                post_id="",
                url="",
                success=False,
                error=str(e),
            )

    def _build_caption(self, script) -> str:
        """Instagram キャプションを構築"""
        hashtag_str = " ".join(f"#{h}" for h in script.hashtags[:30])
        return f"""{script.title}

{script.hook}

{hashtag_str} #reels #インスタ #ためになる"""


class TikTokPoster:
    """TikTok への投稿 (Content Posting API 経由)"""

    def __init__(self, config: dict):
        self.config = config

    def post(self, video_file: VideoFile) -> PostResult:
        """
        TikTok Content Posting API での投稿。
        注意: TikTok for Developers への申請と承認が必要です。
        https://developers.tiktok.com/products/content-posting-api/
        """
        script = video_file.script
        logger.warning(
            "TikTok自動投稿はContent Posting APIの申請が必要です。\n"
            "手動投稿ガイドを表示します。"
        )

        self._show_manual_post_guide(video_file)

        return PostResult(
            platform=Platform.TIKTOK,
            post_id="manual_required",
            url="",
            success=False,
            error="TikTok API requires official application. Please post manually.",
        )

    def _show_manual_post_guide(self, video_file: VideoFile) -> None:
        """手動投稿のガイドを表示"""
        script = video_file.script
        from rich.console import Console
        from rich.panel import Panel

        console = Console()
        hashtags = " ".join(f"#{h}" for h in script.hashtags[:10])

        console.print(Panel(
            f"""[bold yellow]TikTok 手動投稿ガイド[/bold yellow]

[bold]動画ファイル:[/bold] {video_file.video_path}
[bold]サムネイル:[/bold] {video_file.thumbnail_path or 'なし'}

[bold]推奨キャプション:[/bold]
{script.title}

{script.hook}

{hashtags} #fyp #foryou #foryoupage

[bold]手順:[/bold]
1. TikTokアプリを開く
2. 「+」ボタンをタップ
3. 上記の動画ファイルを選択
4. キャプションをコピー＆ペースト
5. 「投稿」をタップ
""",
            title="TikTok 投稿情報",
        ))


class AutoPoster:
    """全プラットフォームへの投稿を管理するメインクラス"""

    def __init__(self, config: dict):
        self.config = config
        self._posters = {}

    def _get_poster(self, platform: str):
        """プラットフォームに対応した Poster を取得"""
        if platform not in self._posters:
            if platform == "youtube":
                self._posters[platform] = YouTubePoster(
                    self.config.get("youtube", {})
                )
            elif platform == "instagram":
                self._posters[platform] = InstagramPoster(
                    self.config.get("instagram", {})
                )
            elif platform == "tiktok":
                self._posters[platform] = TikTokPoster(
                    self.config.get("tiktok", {})
                )
        return self._posters.get(platform)

    def post_all(
        self,
        video_file: VideoFile,
        platforms: Optional[list[str]] = None,
    ) -> list[PostResult]:
        """指定プラットフォームすべてに投稿"""
        if platforms is None:
            platforms = self._get_enabled_platforms()

        results = []
        for platform in platforms:
            poster = self._get_poster(platform)
            if poster is None:
                logger.warning(f"未対応のプラットフォーム: {platform}")
                continue

            logger.info(f"[{platform}] 投稿開始...")
            result = poster.post(video_file)
            results.append(result)

            if result.success:
                logger.info(f"[{platform}] 投稿成功: {result.url}")
            else:
                logger.error(f"[{platform}] 投稿失敗: {result.error}")

            # プラットフォーム間のインターバル
            if platform != platforms[-1]:
                time.sleep(3)

        return results

    def _get_enabled_platforms(self) -> list[str]:
        """設定で有効化されているプラットフォームを取得"""
        enabled = []
        platform_map = {
            "youtube": self.config.get("youtube", {}).get("enabled", False),
            "instagram": self.config.get("instagram", {}).get("enabled", False),
            "tiktok": self.config.get("tiktok", {}).get("enabled", False),
        }
        for platform, is_enabled in platform_map.items():
            if is_enabled:
                enabled.append(platform)
        return enabled

    def save_post_results(self, results: list[PostResult], output_dir: str = "./output/logs") -> str:
        """投稿結果をJSONに保存"""
        import json
        from pathlib import Path

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join(output_dir, f"post_results_{timestamp}.json")

        data = [
            {
                "platform": r.platform.value,
                "post_id": r.post_id,
                "url": r.url,
                "success": r.success,
                "error": r.error,
                "posted_at": r.posted_at.isoformat(),
            }
            for r in results
        ]

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        logger.info(f"投稿結果を保存: {filepath}")
        return filepath
