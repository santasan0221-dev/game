"""
Pipeline Module
リサーチ→分析→台本生成→動画化→投稿の全工程を統括するオーケストレーター。
"""
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.table import Table
from rich.panel import Panel

from .models import ViralPost, ViralPattern, VideoScript, VideoFile, PostResult
from .researcher import ContentResearcher
from .analyzer import ViralAnalyzer
from .script_generator import ScriptGenerator
from .video_creator import VideoCreator
from .poster import AutoPoster
from .utils import load_config, format_number

logger = logging.getLogger("auto_video")
console = Console()


@dataclass
class PipelineResult:
    """パイプライン実行結果"""
    run_id: str
    started_at: datetime
    finished_at: Optional[datetime] = None

    posts_collected: int = 0
    pattern: Optional[ViralPattern] = None
    scripts: list[VideoScript] = field(default_factory=list)
    videos: list[VideoFile] = field(default_factory=list)
    post_results: list[PostResult] = field(default_factory=list)

    errors: list[str] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return len(self.videos) > 0 and len(self.errors) == 0

    @property
    def duration(self) -> Optional[float]:
        if self.finished_at:
            return (self.finished_at - self.started_at).total_seconds()
        return None


class VideoGenerationPipeline:
    """自動ショート動画生成パイプライン"""

    def __init__(self, config: dict):
        self.config = config
        self.api_key = os.environ.get("GEMINI_API_KEY", "")
        if not self.api_key:
            raise ValueError(
                "GEMINI_API_KEY が設定されていません。\n"
                ".env ファイルに GEMINI_API_KEY=your_key を設定してください。\n"
                "APIキー取得: https://aistudio.google.com/app/apikey"
            )

        ai_config = config.get("gemini", {})
        self.model = ai_config.get("model", "gemini-2.0-flash")
        self.temperature = ai_config.get("temperature", 0.8)

        self.researcher = ContentResearcher(config.get("research", {}))
        self.analyzer = ViralAnalyzer(
            api_key=self.api_key,
            model=self.model,
            temperature=self.temperature,
        )
        self.script_gen = ScriptGenerator(
            api_key=self.api_key,
            config=config,
            model=self.model,
        )
        self.video_creator = VideoCreator(config.get("video", {}))
        self.poster = AutoPoster(config.get("posting", {}))

    def run(
        self,
        theme: Optional[str] = None,
        genre: Optional[str] = None,
        platforms: Optional[list[str]] = None,
        videos_count: int = 1,
        post: bool = True,
        dry_run: bool = False,
    ) -> PipelineResult:
        """パイプラインを実行"""
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        result = PipelineResult(run_id=run_id, started_at=datetime.now())

        console.print(Panel(
            f"[bold cyan]Auto Short Video Generator[/bold cyan]\n"
            f"Run ID: {run_id}\n"
            f"テーマ: {theme or '自動選択'} | ジャンル: {genre or '自動'} | "
            f"生成数: {videos_count}",
            title="パイプライン開始"
        ))

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TimeElapsedColumn(),
            console=console,
        ) as progress:

            # Step 1: リサーチ
            task = progress.add_task("[cyan]Step 1: バイラルコンテンツをリサーチ中...", total=None)
            try:
                posts = self.researcher.research(
                    platforms=platforms or self.config.get("research", {}).get("platforms"),
                    query=theme or "",
                )
                result.posts_collected = len(posts)
                self._display_research_results(posts[:5])
                progress.update(task, description=f"[green]Step 1: {len(posts)}件収集完了")
            except Exception as e:
                error_msg = f"リサーチエラー: {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)
                posts = []

            # Step 2: 分析
            task = progress.add_task("[cyan]Step 2: バイラル要素を分析中...", total=None)
            try:
                if posts:
                    pattern = self.analyzer.analyze(posts, genre_hint=genre or "")
                else:
                    logger.warning("投稿が0件のため、デフォルトパターンを使用します")
                    pattern = self.analyzer._default_pattern()

                result.pattern = pattern
                self._display_pattern(pattern)
                progress.update(task, description=f"[green]Step 2: 分析完了 (ジャンル: {pattern.genre})")
            except Exception as e:
                error_msg = f"分析エラー: {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)
                pattern = self.analyzer._default_pattern()
                result.pattern = pattern

            # Step 3: テーマ選択・台本生成
            task = progress.add_task("[cyan]Step 3: 台本を生成中...", total=None)
            try:
                themes = self._select_themes(pattern, theme, videos_count)
                scripts = self.script_gen.generate_batch(pattern, themes)
                result.scripts = scripts

                for script in scripts:
                    filepath = self.script_gen.save_script(
                        script,
                        self.config.get("output", {}).get("scripts_dir", "./output/scripts"),
                    )
                    logger.info(f"台本保存: {filepath}")

                progress.update(task, description=f"[green]Step 3: {len(scripts)}本の台本生成完了")
            except Exception as e:
                error_msg = f"台本生成エラー: {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)
                scripts = []

            # Step 4: 動画生成
            task = progress.add_task("[cyan]Step 4: 動画を生成中...", total=None)
            videos = []
            for i, script in enumerate(scripts):
                try:
                    progress.update(
                        task,
                        description=f"[cyan]Step 4: 動画生成中 ({i+1}/{len(scripts)}): 「{script.title[:20]}」"
                    )

                    if dry_run:
                        self.video_creator.preview_script(script)
                        logger.info(f"[DRY RUN] 動画生成をスキップ: 「{script.title}」")
                        continue

                    video = self.video_creator.create(
                        script,
                        self.config.get("output", {}).get("videos_dir", "./output/videos"),
                    )
                    videos.append(video)
                except Exception as e:
                    error_msg = f"動画生成エラー ({script.title}): {e}"
                    logger.error(error_msg)
                    result.errors.append(error_msg)

            result.videos = videos
            progress.update(task, description=f"[green]Step 4: {len(videos)}本の動画生成完了")

            # Step 5: 投稿
            if post and not dry_run and videos:
                task = progress.add_task("[cyan]Step 5: SNSに投稿中...", total=None)
                all_post_results = []

                for video in videos:
                    post_results = self.poster.post_all(video)
                    all_post_results.extend(post_results)
                    self.poster.save_post_results(
                        post_results,
                        self.config.get("output", {}).get("logs_dir", "./output/logs"),
                    )

                result.post_results = all_post_results
                success_count = sum(1 for r in all_post_results if r.success)
                progress.update(
                    task,
                    description=f"[green]Step 5: {success_count}/{len(all_post_results)}件投稿完了"
                )
            elif dry_run:
                logger.info("[DRY RUN] 投稿をスキップしました")

        result.finished_at = datetime.now()
        self._display_summary(result)
        return result

    def _select_themes(
        self, pattern: ViralPattern, theme: Optional[str], count: int
    ) -> list[str]:
        """テーマを選択（指定がなければ自動提案）"""
        if theme:
            return [theme] * count

        suggestions = self.script_gen.suggest_themes(pattern, count=count)
        themes = [s["theme"] for s in suggestions[:count]]

        if not themes:
            themes = [f"{pattern.genre}の豆知識"]

        console.print(f"\n[bold]自動選択されたテーマ:[/bold]")
        for i, t in enumerate(themes, 1):
            console.print(f"  {i}. {t}")

        return themes

    def _display_research_results(self, posts: list[ViralPost]) -> None:
        """リサーチ結果を表示"""
        if not posts:
            return

        table = Table(title="トップバイラル投稿", show_header=True)
        table.add_column("プラットフォーム", style="cyan")
        table.add_column("タイトル")
        table.add_column("視聴回数", justify="right")
        table.add_column("エンゲージメント", justify="right")

        for post in posts:
            table.add_row(
                post.platform.value,
                post.title[:40] + "..." if len(post.title) > 40 else post.title,
                format_number(post.view_count),
                f"{post.engagement_rate:.2f}%",
            )

        console.print(table)

    def _display_pattern(self, pattern: ViralPattern) -> None:
        """分析パターンを表示"""
        console.print(Panel(
            f"[bold]ジャンル:[/bold] {pattern.genre}\n"
            f"[bold]コンテンツタイプ:[/bold] {pattern.content_type}\n"
            f"[bold]フックスタイル:[/bold] {pattern.hook_style}\n"
            f"[bold]感情トリガー:[/bold] {', '.join(pattern.emotional_triggers)}\n"
            f"[bold]最適時間:[/bold] {pattern.optimal_duration}秒\n"
            f"[bold]ターゲット:[/bold] {pattern.target_audience}",
            title="バイラルパターン分析",
        ))

    def _display_summary(self, result: PipelineResult) -> None:
        """実行サマリーを表示"""
        status = "[green]成功[/green]" if result.success else "[red]エラーあり[/red]"
        duration = f"{result.duration:.1f}秒" if result.duration else "不明"

        console.print(Panel(
            f"[bold]ステータス:[/bold] {status}\n"
            f"[bold]実行時間:[/bold] {duration}\n"
            f"[bold]収集投稿数:[/bold] {result.posts_collected}件\n"
            f"[bold]生成台本数:[/bold] {len(result.scripts)}本\n"
            f"[bold]生成動画数:[/bold] {len(result.videos)}本\n"
            f"[bold]投稿成功数:[/bold] {sum(1 for r in result.post_results if r.success)}件\n"
            + (f"\n[red]エラー:[/red]\n" + "\n".join(f"• {e}" for e in result.errors)
               if result.errors else ""),
            title=f"パイプライン完了 (Run: {result.run_id})",
        ))

        # 生成動画のパスを表示
        if result.videos:
            console.print("\n[bold]生成された動画:[/bold]")
            for video in result.videos:
                console.print(f"  • {video.video_path}")

        # 投稿URLを表示
        if result.post_results:
            console.print("\n[bold]投稿URL:[/bold]")
            for pr in result.post_results:
                if pr.success:
                    console.print(f"  • [{pr.platform.value}] {pr.url}")
