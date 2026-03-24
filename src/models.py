"""Data models for the Auto Short Video Generator pipeline."""
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime
from enum import Enum


class Platform(str, Enum):
    YOUTUBE_SHORTS = "youtube_shorts"
    TIKTOK = "tiktok"
    INSTAGRAM_REELS = "instagram_reels"


class VideoStatus(str, Enum):
    PENDING = "pending"
    SCRIPTED = "scripted"
    RENDERED = "rendered"
    POSTED = "posted"
    FAILED = "failed"


@dataclass
class ViralPost:
    """バイラル投稿データ"""
    platform: Platform
    post_id: str
    title: str
    description: str
    view_count: int
    like_count: int
    comment_count: int
    share_count: int
    duration: int  # seconds
    url: str
    thumbnail_url: Optional[str] = None
    hashtags: list[str] = field(default_factory=list)
    posted_at: Optional[datetime] = None

    @property
    def engagement_rate(self) -> float:
        if self.view_count == 0:
            return 0.0
        return (self.like_count + self.comment_count + self.share_count) / self.view_count * 100


@dataclass
class ViralPattern:
    """バイラル要素の分析結果"""
    hook_style: str           # 掴みのスタイル (疑問形, 驚き, 共感など)
    content_type: str         # コンテンツタイプ (知識, エンタメ, ハウツーなど)
    pacing: str               # テンポ (速い, 中程度, ゆっくり)
    emotional_triggers: list[str]  # 感情トリガー
    key_elements: list[str]   # 成功の重要要素
    target_audience: str      # ターゲット層
    optimal_duration: int     # 最適な動画時間 (秒)
    title_pattern: str        # タイトルのパターン
    cta_style: str            # CTA のスタイル
    genre: str                # ジャンル


@dataclass
class VideoScript:
    """動画台本"""
    title: str
    genre: str
    target_audience: str
    hook: str                 # 最初3秒の掴み
    main_content: list[str]  # メインコンテンツのセクション
    cta: str                  # コールトゥアクション
    hashtags: list[str]
    estimated_duration: int   # 推定時間 (秒)
    narration_text: str       # ナレーション全文
    on_screen_texts: list[str]  # 画面表示テキスト
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class VideoFile:
    """生成された動画ファイル"""
    script: VideoScript
    video_path: str
    thumbnail_path: Optional[str] = None
    duration: Optional[float] = None
    file_size: Optional[int] = None
    status: VideoStatus = VideoStatus.RENDERED
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class PostResult:
    """投稿結果"""
    platform: Platform
    post_id: str
    url: str
    posted_at: datetime = field(default_factory=datetime.now)
    success: bool = True
    error: Optional[str] = None
