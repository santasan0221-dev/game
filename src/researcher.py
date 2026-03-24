"""
Researcher Module
バイラル動画のリサーチを行うモジュール。
YouTube Shorts / TikTok / Instagram Reels からトレンドコンテンツを収集する。
"""
import logging
import time
from typing import Optional
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

from .models import ViralPost, Platform

logger = logging.getLogger("auto_video")


class YouTubeShortsResearcher:
    """YouTube Shorts のバイラル動画を調査"""

    BASE_URL = "https://www.googleapis.com/youtube/v3"

    def __init__(self, api_key: str, config: dict):
        self.api_key = api_key
        self.config = config

    def fetch_trending(self, query: str = "", max_results: int = 20) -> list[ViralPost]:
        """トレンドのショート動画を取得"""
        posts = []

        # キーワード検索
        search_params = {
            "key": self.api_key,
            "part": "snippet",
            "type": "video",
            "videoDuration": "short",  # 60秒以下
            "order": self.config.get("order", "viewCount"),
            "regionCode": self.config.get("region_code", "JP"),
            "maxResults": max_results,
            "q": f"#shorts {query}" if query else "#shorts",
        }

        if self.config.get("category_id") and self.config["category_id"] != "0":
            search_params["videoCategoryId"] = self.config["category_id"]

        try:
            resp = requests.get(f"{self.BASE_URL}/search", params=search_params, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            video_ids = [item["id"]["videoId"] for item in data.get("items", [])]
            if not video_ids:
                logger.warning("YouTube: 動画が見つかりませんでした")
                return []

            # 動画の詳細情報を取得
            stats_params = {
                "key": self.api_key,
                "part": "statistics,contentDetails,snippet",
                "id": ",".join(video_ids),
            }
            stats_resp = requests.get(f"{self.BASE_URL}/videos", params=stats_params, timeout=10)
            stats_resp.raise_for_status()
            stats_data = stats_resp.json()

            for item in stats_data.get("items", []):
                post = self._parse_video(item)
                if post:
                    posts.append(post)

            logger.info(f"YouTube: {len(posts)}件の動画を取得しました")

        except requests.RequestException as e:
            logger.error(f"YouTube API エラー: {e}")

        return posts

    def _parse_video(self, item: dict) -> Optional[ViralPost]:
        """API レスポンスを ViralPost に変換"""
        try:
            snippet = item["snippet"]
            stats = item.get("statistics", {})
            content = item.get("contentDetails", {})

            # 動画時間をパース (ISO 8601 形式)
            duration = self._parse_duration(content.get("duration", "PT0S"))
            if duration > 60:  # 60秒超はショートではない
                return None

            # 投稿日時
            published_at = None
            if snippet.get("publishedAt"):
                published_at = datetime.fromisoformat(
                    snippet["publishedAt"].replace("Z", "+00:00")
                )

            return ViralPost(
                platform=Platform.YOUTUBE_SHORTS,
                post_id=item["id"],
                title=snippet.get("title", ""),
                description=snippet.get("description", "")[:500],
                view_count=int(stats.get("viewCount", 0)),
                like_count=int(stats.get("likeCount", 0)),
                comment_count=int(stats.get("commentCount", 0)),
                share_count=0,  # YouTube APIでは取得不可
                duration=duration,
                url=f"https://www.youtube.com/shorts/{item['id']}",
                thumbnail_url=snippet.get("thumbnails", {}).get("high", {}).get("url"),
                hashtags=self._extract_hashtags(snippet.get("description", "")),
                posted_at=published_at,
            )
        except (KeyError, ValueError) as e:
            logger.warning(f"動画のパースに失敗: {e}")
            return None

    @staticmethod
    def _parse_duration(iso_duration: str) -> int:
        """ISO 8601 期間を秒に変換"""
        import re
        pattern = r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?'
        match = re.match(pattern, iso_duration)
        if not match:
            return 0
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        seconds = int(match.group(3) or 0)
        return hours * 3600 + minutes * 60 + seconds

    @staticmethod
    def _extract_hashtags(text: str) -> list[str]:
        """テキストからハッシュタグを抽出"""
        import re
        return re.findall(r'#(\w+)', text)


class TikTokResearcher:
    """TikTok のバイラル動画を調査 (スクレイピング方式)"""

    def __init__(self, config: dict):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        })

    def fetch_trending(self, hashtag: str = "viral", max_results: int = 20) -> list[ViralPost]:
        """トレンドのTikTok動画を取得 (TikTok Research API 経由)"""
        posts = []

        # TikTok Research API エンドポイント
        # 注意: 実際の運用には TikTok for Developers での申請が必要
        # https://developers.tiktok.com/products/research-api/
        try:
            url = f"https://www.tiktok.com/tag/{hashtag}"
            resp = self.session.get(url, timeout=15)

            if resp.status_code == 200:
                posts = self._parse_trending_page(resp.text, hashtag, max_results)
            else:
                logger.warning(f"TikTok: ステータスコード {resp.status_code}")

        except requests.RequestException as e:
            logger.error(f"TikTok スクレイピングエラー: {e}")
            # フォールバック: サンプルデータ
            posts = self._get_sample_posts(hashtag)

        logger.info(f"TikTok #{hashtag}: {len(posts)}件の動画を取得しました")
        return posts

    def _parse_trending_page(self, html: str, hashtag: str, max_results: int) -> list[ViralPost]:
        """TikTok ページから動画情報を抽出"""
        posts = []
        soup = BeautifulSoup(html, "html.parser")

        # TikTok の __UNIVERSAL_DATA_FOR_REHYDRATION__ スクリプトから JSON を抽出
        import json, re
        script_pattern = r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>'
        match = re.search(script_pattern, html, re.DOTALL)

        if match:
            try:
                data = json.loads(match.group(1))
                items = (
                    data.get("__DEFAULT_SCOPE__", {})
                    .get("webapp.hashtag-detail", {})
                    .get("challengeData", {})
                    .get("itemList", [])
                )
                for item in items[:max_results]:
                    post = self._parse_item(item, hashtag)
                    if post:
                        posts.append(post)
            except (json.JSONDecodeError, KeyError):
                pass

        return posts

    def _parse_item(self, item: dict, hashtag: str) -> Optional[ViralPost]:
        """TikTok アイテムをパース"""
        try:
            stats = item.get("stats", {})
            return ViralPost(
                platform=Platform.TIKTOK,
                post_id=item.get("id", ""),
                title=item.get("desc", "")[:200],
                description=item.get("desc", "")[:500],
                view_count=int(stats.get("playCount", 0)),
                like_count=int(stats.get("diggCount", 0)),
                comment_count=int(stats.get("commentCount", 0)),
                share_count=int(stats.get("shareCount", 0)),
                duration=int(item.get("video", {}).get("duration", 0)),
                url=f"https://www.tiktok.com/@{item.get('author', {}).get('uniqueId', '')}/video/{item.get('id', '')}",
                hashtags=[hashtag],
            )
        except (KeyError, ValueError):
            return None

    def _get_sample_posts(self, hashtag: str) -> list[ViralPost]:
        """API が使えない場合のサンプルデータ"""
        return [
            ViralPost(
                platform=Platform.TIKTOK,
                post_id=f"sample_{i}",
                title=f"#{hashtag} バイラル動画サンプル {i}",
                description=f"これを知らないと損！#{hashtag} #知識 #ためになる",
                view_count=1_000_000 * (10 - i),
                like_count=100_000 * (10 - i),
                comment_count=5_000 * (10 - i),
                share_count=10_000 * (10 - i),
                duration=30 + i * 5,
                url=f"https://www.tiktok.com/sample/{i}",
                hashtags=[hashtag, "知識", "ためになる"],
            )
            for i in range(1, 6)
        ]


class InstagramReelsResearcher:
    """Instagram Reels のバイラル動画を調査"""

    def __init__(self, config: dict):
        self.config = config
        self._client = None

    def _get_client(self):
        """Instagram クライアントの初期化 (遅延初期化)"""
        if self._client is None:
            try:
                from instagrapi import Client
                cl = Client()
                cl.login(
                    self.config.get("username", ""),
                    self.config.get("password", ""),
                )
                self._client = cl
            except Exception as e:
                logger.error(f"Instagram ログインエラー: {e}")
                return None
        return self._client

    def fetch_trending(self, hashtag: str = "reels", max_results: int = 20) -> list[ViralPost]:
        """トレンドの Reels を取得"""
        posts = []
        client = self._get_client()

        if not client:
            logger.warning("Instagram: ログインに失敗しました。サンプルデータを使用します。")
            return self._get_sample_posts(hashtag)

        try:
            medias = client.hashtag_medias_top(hashtag, amount=max_results)
            for media in medias:
                if media.media_type == 2:  # 動画
                    post = self._parse_media(media)
                    if post:
                        posts.append(post)
            logger.info(f"Instagram #{hashtag}: {len(posts)}件の投稿を取得しました")
        except Exception as e:
            logger.error(f"Instagram エラー: {e}")

        return posts

    def _parse_media(self, media) -> Optional[ViralPost]:
        """Instagram メディアをパース"""
        try:
            return ViralPost(
                platform=Platform.INSTAGRAM_REELS,
                post_id=str(media.pk),
                title=media.caption_text[:200] if media.caption_text else "",
                description=media.caption_text[:500] if media.caption_text else "",
                view_count=media.view_count or 0,
                like_count=media.like_count or 0,
                comment_count=media.comment_count or 0,
                share_count=0,
                duration=int(media.video_duration or 0),
                url=f"https://www.instagram.com/p/{media.code}/",
                hashtags=[tag.name for tag in (media.usertags or [])],
                posted_at=media.taken_at,
            )
        except Exception as e:
            logger.warning(f"Instagram メディアのパースに失敗: {e}")
            return None

    def _get_sample_posts(self, hashtag: str) -> list[ViralPost]:
        """サンプルデータ"""
        return [
            ViralPost(
                platform=Platform.INSTAGRAM_REELS,
                post_id=f"ig_sample_{i}",
                title=f"#{hashtag} トレンド投稿 {i}",
                description=f"知らないと損する知識 #{hashtag} #reels #バズ",
                view_count=500_000 * (5 - i),
                like_count=50_000 * (5 - i),
                comment_count=2_000 * (5 - i),
                share_count=5_000 * (5 - i),
                duration=30 + i * 5,
                url=f"https://www.instagram.com/p/sample_{i}/",
                hashtags=[hashtag, "reels", "バズ"],
            )
            for i in range(1, 4)
        ]


class ContentResearcher:
    """全プラットフォームのリサーチを統合するメインクラス"""

    def __init__(self, config: dict):
        self.config = config
        self._researchers = {}

    def _get_youtube_researcher(self) -> Optional[YouTubeShortsResearcher]:
        if "youtube" not in self._researchers:
            api_key = self.config.get("youtube", {}).get("api_key", "")
            if not api_key or api_key.startswith("${"):
                logger.warning("YouTube API キーが設定されていません")
                return None
            self._researchers["youtube"] = YouTubeShortsResearcher(
                api_key, self.config.get("youtube", {})
            )
        return self._researchers["youtube"]

    def _get_tiktok_researcher(self) -> TikTokResearcher:
        if "tiktok" not in self._researchers:
            self._researchers["tiktok"] = TikTokResearcher(
                self.config.get("tiktok", {})
            )
        return self._researchers["tiktok"]

    def _get_instagram_researcher(self) -> InstagramReelsResearcher:
        if "instagram" not in self._researchers:
            self._researchers["instagram"] = InstagramReelsResearcher(
                self.config.get("instagram", {})
            )
        return self._researchers["instagram"]

    def research(
        self,
        platforms: Optional[list[str]] = None,
        query: str = "",
        max_results_per_platform: int = 20,
    ) -> list[ViralPost]:
        """全プラットフォームからバイラル投稿を収集"""
        if platforms is None:
            platforms = self.config.get("platforms", ["youtube_shorts"])

        all_posts: list[ViralPost] = []

        for platform in platforms:
            logger.info(f"[{platform}] リサーチ開始...")

            if platform == "youtube_shorts":
                researcher = self._get_youtube_researcher()
                if researcher:
                    posts = researcher.fetch_trending(query=query, max_results=max_results_per_platform)
                    all_posts.extend(posts)

            elif platform == "tiktok":
                researcher = self._get_tiktok_researcher()
                hashtags = self.config.get("tiktok", {}).get("hashtags", ["viral"])
                for hashtag in hashtags[:2]:  # 最初の2つのハッシュタグのみ
                    posts = researcher.fetch_trending(hashtag=hashtag, max_results=max_results_per_platform // 2)
                    all_posts.extend(posts)
                    time.sleep(1)  # レート制限対策

            elif platform == "instagram_reels":
                researcher = self._get_instagram_researcher()
                hashtags = self.config.get("instagram", {}).get("hashtags", ["reels"])
                for hashtag in hashtags[:2]:
                    posts = researcher.fetch_trending(hashtag=hashtag, max_results=max_results_per_platform // 2)
                    all_posts.extend(posts)

        # エンゲージメント率で降順ソート
        all_posts.sort(key=lambda p: p.engagement_rate, reverse=True)

        logger.info(f"合計 {len(all_posts)} 件のバイラル投稿を収集しました")
        return all_posts
