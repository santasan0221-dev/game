#!/usr/bin/env python3
"""
Auto Short Video Generator
TikTok・YouTube Shorts・Instagram Reelsのバイラル投稿を自動リサーチ→分析→台本生成→動画化→投稿するツール。

使い方:
    python main.py run                          # 全自動実行
    python main.py run --theme "筋トレ"         # テーマ指定
    python main.py run --genre "健康・美容"      # ジャンル指定
    python main.py run --count 3               # 動画本数指定
    python main.py run --dry-run               # 投稿なしのテスト実行
    python main.py research                    # リサーチのみ
    python main.py script --theme "テーマ"      # 台本生成のみ
    python main.py schedule                    # スケジューラー起動
"""
import os
import sys
import click
from pathlib import Path

# カレントディレクトリをパスに追加
sys.path.insert(0, str(Path(__file__).parent))

from src.utils import setup_logging, load_config
from rich.console import Console

console = Console()


@click.group()
@click.option("--config", default="config.yaml", help="設定ファイルのパス")
@click.pass_context
def cli(ctx, config):
    """Auto Short Video Generator - バイラル動画自動生成ツール"""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config


@cli.command()
@click.option("--theme", "-t", default=None, help="動画のテーマ（指定なし=自動）")
@click.option("--genre", "-g", default=None, help="コンテンツジャンル")
@click.option("--count", "-n", default=1, show_default=True, help="生成する動画本数")
@click.option("--platforms", "-p", multiple=True, help="リサーチするプラットフォーム")
@click.option("--no-post", is_flag=True, default=False, help="SNS投稿をスキップ")
@click.option("--dry-run", is_flag=True, default=False, help="動画生成・投稿をスキップ（テスト用）")
@click.pass_context
def run(ctx, theme, genre, count, platforms, no_post, dry_run):
    """バイラル動画を自動生成・投稿する（メインコマンド）"""
    logger = setup_logging()

    try:
        config = load_config(ctx.obj["config_path"])
    except FileNotFoundError as e:
        console.print(f"[red]エラー: {e}[/red]")
        sys.exit(1)

    from src.pipeline import VideoGenerationPipeline

    try:
        pipeline = VideoGenerationPipeline(config)
        result = pipeline.run(
            theme=theme,
            genre=genre,
            platforms=list(platforms) if platforms else None,
            videos_count=count,
            post=not no_post,
            dry_run=dry_run,
        )

        sys.exit(0 if result.success else 1)

    except ValueError as e:
        console.print(f"[red]設定エラー: {e}[/red]")
        sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n[yellow]キャンセルされました[/yellow]")
        sys.exit(130)


@cli.command()
@click.option("--platforms", "-p", multiple=True, help="リサーチするプラットフォーム")
@click.option("--query", "-q", default="", help="検索クエリ")
@click.option("--max", "-n", default=20, show_default=True, help="取得件数（プラットフォームごと）")
@click.option("--output", "-o", default=None, help="結果を保存するJSONファイル")
@click.pass_context
def research(ctx, platforms, query, max, output):
    """バイラルコンテンツのリサーチのみ実行する"""
    import json
    from src.researcher import ContentResearcher
    from src.utils import format_number
    from rich.table import Table

    logger = setup_logging()

    try:
        config = load_config(ctx.obj["config_path"])
    except FileNotFoundError as e:
        console.print(f"[red]エラー: {e}[/red]")
        sys.exit(1)

    researcher = ContentResearcher(config.get("research", {}))
    posts = researcher.research(
        platforms=list(platforms) if platforms else None,
        query=query,
        max_results_per_platform=max,
    )

    table = Table(title=f"バイラル投稿リサーチ結果 ({len(posts)}件)", show_header=True)
    table.add_column("#", justify="right")
    table.add_column("プラットフォーム")
    table.add_column("タイトル")
    table.add_column("視聴回数", justify="right")
    table.add_column("エンゲージメント", justify="right")
    table.add_column("時間(秒)", justify="right")

    for i, post in enumerate(posts, 1):
        table.add_row(
            str(i),
            post.platform.value,
            post.title[:45] + "..." if len(post.title) > 45 else post.title,
            format_number(post.view_count),
            f"{post.engagement_rate:.2f}%",
            str(post.duration),
        )

    console.print(table)

    if output:
        data = [
            {
                "platform": p.platform.value,
                "post_id": p.post_id,
                "title": p.title,
                "description": p.description,
                "view_count": p.view_count,
                "like_count": p.like_count,
                "comment_count": p.comment_count,
                "engagement_rate": p.engagement_rate,
                "duration": p.duration,
                "url": p.url,
                "hashtags": p.hashtags,
            }
            for p in posts
        ]
        with open(output, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        console.print(f"[green]結果を保存しました: {output}[/green]")


@cli.command()
@click.option("--theme", "-t", required=True, help="台本のテーマ")
@click.option("--genre", "-g", default=None, help="コンテンツジャンル")
@click.option("--count", "-n", default=1, show_default=True, help="生成する台本数")
@click.option("--preview", is_flag=True, default=False, help="台本をコンソールに表示")
@click.pass_context
def script(ctx, theme, genre, count, preview):
    """台本のみ生成する（動画化しない）"""
    logger = setup_logging()

    try:
        config = load_config(ctx.obj["config_path"])
    except FileNotFoundError as e:
        console.print(f"[red]エラー: {e}[/red]")
        sys.exit(1)

    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        console.print("[red]GEMINI_API_KEY が設定されていません[/red]")
        console.print("[dim]取得: https://aistudio.google.com/app/apikey[/dim]")
        sys.exit(1)

    from src.analyzer import ViralAnalyzer
    from src.script_generator import ScriptGenerator
    from src.video_creator import VideoCreator

    ai_config = config.get("gemini", {})
    model = ai_config.get("model", "gemini-2.0-flash")

    # デフォルトパターンを使用
    analyzer = ViralAnalyzer(api_key, model)
    pattern = analyzer._default_pattern()
    if genre:
        pattern.genre = genre

    script_gen = ScriptGenerator(api_key, config, model)
    themes = [theme] * count
    scripts = script_gen.generate_batch(pattern, themes)

    for s in scripts:
        if preview:
            video_creator = VideoCreator(config.get("video", {}))
            video_creator.preview_script(s)

        filepath = script_gen.save_script(
            s,
            config.get("output", {}).get("scripts_dir", "./output/scripts"),
        )
        console.print(f"[green]台本保存: {filepath}[/green]")


@cli.command()
@click.argument("script_path")
@click.option("--output-dir", "-o", default=None, help="動画出力先ディレクトリ")
@click.pass_context
def render(ctx, script_path, output_dir):
    """既存の台本JSONから動画を生成する"""
    logger = setup_logging()

    try:
        config = load_config(ctx.obj["config_path"])
    except FileNotFoundError as e:
        console.print(f"[red]エラー: {e}[/red]")
        sys.exit(1)

    from src.script_generator import ScriptGenerator
    from src.video_creator import VideoCreator

    if not os.path.exists(script_path):
        console.print(f"[red]台本ファイルが見つかりません: {script_path}[/red]")
        sys.exit(1)

    script = ScriptGenerator.load_script(script_path)
    output_dir = output_dir or config.get("output", {}).get("videos_dir", "./output/videos")

    video_creator = VideoCreator(config.get("video", {}))
    video = video_creator.create(script, output_dir)

    console.print(f"[green]動画生成完了: {video.video_path}[/green]")


@cli.command()
@click.argument("video_path")
@click.option("--platforms", "-p", multiple=True, help="投稿するプラットフォーム")
@click.option("--script-path", default=None, help="台本JSONファイルのパス")
@click.pass_context
def post(ctx, video_path, platforms, script_path):
    """既存の動画をSNSに投稿する"""
    logger = setup_logging()

    try:
        config = load_config(ctx.obj["config_path"])
    except FileNotFoundError as e:
        console.print(f"[red]エラー: {e}[/red]")
        sys.exit(1)

    if not os.path.exists(video_path):
        console.print(f"[red]動画ファイルが見つかりません: {video_path}[/red]")
        sys.exit(1)

    from src.models import VideoFile
    from src.poster import AutoPoster

    if script_path:
        from src.script_generator import ScriptGenerator
        script = ScriptGenerator.load_script(script_path)
    else:
        # ダミースクリプト
        from src.models import VideoScript
        from datetime import datetime
        script = VideoScript(
            title=os.path.basename(video_path),
            genre="その他",
            target_audience="全般",
            hook="",
            main_content=[],
            cta="フォローよろしく！",
            hashtags=["shorts", "ショート"],
            estimated_duration=30,
            narration_text="",
            on_screen_texts=[],
        )

    video_file = VideoFile(
        script=script,
        video_path=video_path,
    )

    poster = AutoPoster(config.get("posting", {}))
    results = poster.post_all(
        video_file,
        platforms=list(platforms) if platforms else None,
    )

    poster.save_post_results(results, config.get("output", {}).get("logs_dir", "./output/logs"))


@cli.command()
@click.pass_context
def schedule(ctx):
    """スケジューラーを起動して定期実行する"""
    import schedule as sched
    import time

    logger = setup_logging()

    try:
        config = load_config(ctx.obj["config_path"])
    except FileNotFoundError as e:
        console.print(f"[red]エラー: {e}[/red]")
        sys.exit(1)

    pipeline_config = config.get("pipeline", {})
    cron_str = pipeline_config.get("schedule", "0 9 * * *")
    videos_per_run = pipeline_config.get("videos_per_run", 1)

    # cron形式を解析（簡易版: "0 9 * * *" → 毎日9時）
    cron_parts = cron_str.split()
    hour = cron_parts[1] if len(cron_parts) > 1 else "9"
    minute = cron_parts[0] if len(cron_parts) > 0 else "0"
    run_time = f"{hour.zfill(2)}:{minute.zfill(2)}"

    console.print(f"[cyan]スケジューラー起動: 毎日 {run_time} に {videos_per_run}本生成[/cyan]")
    console.print("[dim]Ctrl+C で停止[/dim]")

    from src.pipeline import VideoGenerationPipeline

    def scheduled_run():
        console.print(f"\n[cyan]定期実行開始: {time.strftime('%Y-%m-%d %H:%M:%S')}[/cyan]")
        try:
            pipeline = VideoGenerationPipeline(config)
            pipeline.run(videos_count=videos_per_run)
        except Exception as e:
            logger.error(f"定期実行エラー: {e}")

    sched.every().day.at(run_time).do(scheduled_run)

    try:
        while True:
            sched.run_pending()
            time.sleep(60)
    except KeyboardInterrupt:
        console.print("\n[yellow]スケジューラーを停止しました[/yellow]")


@cli.command()
@click.pass_context
def setup(ctx):
    """初期セットアップ（ディレクトリ作成・設定確認）"""
    from rich.table import Table

    # ディレクトリ作成
    dirs = [
        "output/scripts",
        "output/videos",
        "output/logs",
        "assets/bgm",
        "assets/fonts",
        "credentials",
    ]
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)
        console.print(f"[green]✓[/green] {d}/")

    # .env ファイルの確認
    if not Path(".env").exists():
        import shutil
        if Path(".env.example").exists():
            shutil.copy(".env.example", ".env")
            console.print("[yellow]✓ .env ファイルを作成しました。APIキーを設定してください。[/yellow]")

    # 設定確認
    console.print("\n[bold]環境変数チェック:[/bold]")
    table = Table(show_header=True)
    table.add_column("変数名")
    table.add_column("状態")

    env_vars = [
        ("GEMINI_API_KEY", "必須 (https://aistudio.google.com/app/apikey)"),
        ("YOUTUBE_API_KEY", "YouTube Shorts リサーチに必要"),
        ("INSTAGRAM_USERNAME", "Instagram に必要"),
        ("INSTAGRAM_PASSWORD", "Instagram に必要"),
    ]

    for var, desc in env_vars:
        value = os.environ.get(var, "")
        status = "[green]設定済み[/green]" if value and not value.startswith("your_") else f"[red]未設定[/red] ({desc})"
        table.add_row(var, status)

    console.print(table)
    console.print("\n[bold]セットアップ完了！[/bold]")
    console.print("次のコマンドで実行してみましょう:")
    console.print("  python main.py run --dry-run  # テスト実行")
    console.print("  python main.py run            # 本番実行")


if __name__ == "__main__":
    cli(obj={})
