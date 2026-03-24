"""
Video Creator Module
台本をもとに縦型ショート動画（9:16）を生成するモジュール。
moviepy + gTTS を使って動画を自動生成する。
"""
import io
import logging
import os
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from gtts import gTTS

from .models import VideoScript, VideoFile
from .utils import sanitize_filename

logger = logging.getLogger("auto_video")


class TTSEngine:
    """テキスト音声変換エンジン"""

    def __init__(self, language: str = "ja", speed: float = 1.2):
        self.language = language
        self.speed = speed

    def synthesize(self, text: str, output_path: str) -> str:
        """テキストを音声ファイルに変換"""
        try:
            tts = gTTS(text=text, lang=self.language, slow=(self.speed < 1.0))
            tts.save(output_path)
            logger.debug(f"TTS生成完了: {output_path}")
            return output_path
        except Exception as e:
            logger.error(f"TTS生成エラー: {e}")
            raise

    def synthesize_segments(
        self, texts: list[str], output_dir: str
    ) -> list[str]:
        """複数のテキストを個別の音声ファイルに変換"""
        paths = []
        for i, text in enumerate(texts):
            path = os.path.join(output_dir, f"segment_{i:03d}.mp3")
            self.synthesize(text, path)
            paths.append(path)
        return paths


class TextRenderer:
    """画像上にテキストをレンダリングするクラス"""

    DEFAULT_FONT_SIZE = 72
    LINE_SPACING = 1.3

    def __init__(self, config: dict):
        self.config = config
        self.font_size = config.get("font_size", self.DEFAULT_FONT_SIZE)
        self.font_color = config.get("font_color", "white")
        self.stroke_color = config.get("stroke_color", "black")
        self.stroke_width = config.get("stroke_width", 3)
        self._font = None

    def _get_font(self, size: int) -> ImageFont.ImageFont:
        """フォントを取得（日本語対応）"""
        font_candidates = [
            # Linux
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJKjp-Bold.otf",
            "/usr/share/fonts/truetype/vlgothic/VL-Gothic-Regular.ttf",
            # macOS
            "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
            "/Library/Fonts/Arial Unicode.ttf",
            # Windows
            "C:/Windows/Fonts/msgothic.ttc",
            # assets フォルダ
            "./assets/fonts/NotoSansCJKjp-Bold.otf",
        ]

        for font_path in font_candidates:
            if os.path.exists(font_path):
                try:
                    return ImageFont.truetype(font_path, size)
                except Exception:
                    continue

        logger.warning("日本語フォントが見つかりません。デフォルトフォントを使用します。")
        return ImageFont.load_default()

    def render_frame(
        self,
        width: int,
        height: int,
        text: str,
        bg_colors: Optional[tuple] = None,
        subtitle: Optional[str] = None,
        progress: float = 0.0,  # 0.0 ~ 1.0
    ) -> Image.Image:
        """テキストフレームを生成"""
        # 背景作成
        img = self._create_background(width, height, bg_colors)
        draw = ImageDraw.Draw(img)

        # メインテキストの描画
        self._draw_wrapped_text(
            draw, text, width, height,
            font_size=self.font_size,
            y_ratio=0.45,
        )

        # サブタイトル（あれば）
        if subtitle:
            self._draw_wrapped_text(
                draw, subtitle, width, height,
                font_size=self.font_size // 2,
                y_ratio=0.75,
                color=(200, 200, 200),
            )

        # プログレスバー
        if progress > 0:
            bar_height = 8
            bar_width = int(width * progress)
            draw.rectangle(
                [(0, height - bar_height), (bar_width, height)],
                fill=(255, 87, 51),
            )

        return img

    def _create_background(
        self, width: int, height: int, colors: Optional[tuple] = None
    ) -> Image.Image:
        """グラデーション背景を作成"""
        if colors is None:
            colors = ((26, 26, 46), (22, 33, 62))  # デフォルトのダークブルー

        img = Image.new("RGB", (width, height))
        pixels = img.load()

        color1 = self._parse_color(colors[0])
        color2 = self._parse_color(colors[1] if len(colors) > 1 else colors[0])

        for y in range(height):
            ratio = y / height
            r = int(color1[0] * (1 - ratio) + color2[0] * ratio)
            g = int(color1[1] * (1 - ratio) + color2[1] * ratio)
            b = int(color1[2] * (1 - ratio) + color2[2] * ratio)
            for x in range(width):
                pixels[x, y] = (r, g, b)

        return img

    def _parse_color(self, color) -> tuple:
        """色をRGBタプルに変換"""
        if isinstance(color, str) and color.startswith("#"):
            h = color.lstrip("#")
            return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
        if isinstance(color, (list, tuple)):
            return tuple(color)
        return (255, 255, 255)

    def _draw_wrapped_text(
        self,
        draw: ImageDraw.Draw,
        text: str,
        width: int,
        height: int,
        font_size: int,
        y_ratio: float = 0.5,
        color: tuple = (255, 255, 255),
    ):
        """自動折り返しでテキストを描画"""
        font = self._get_font(font_size)
        max_width = width * 0.85

        # テキストを折り返す
        lines = self._wrap_text(text, font, max_width)

        # 合計テキスト高さを計算
        line_height = font_size * self.LINE_SPACING
        total_height = line_height * len(lines)
        y = height * y_ratio - total_height / 2

        for line in lines:
            # テキスト幅を取得
            try:
                bbox = draw.textbbox((0, 0), line, font=font)
                text_width = bbox[2] - bbox[0]
            except AttributeError:
                text_width = font.getsize(line)[0]

            x = (width - text_width) / 2

            # ストローク（アウトライン）
            sw = self.stroke_width
            for dx in range(-sw, sw + 1):
                for dy in range(-sw, sw + 1):
                    if dx != 0 or dy != 0:
                        draw.text(
                            (x + dx, y + dy), line, font=font,
                            fill=self._parse_color(self.stroke_color)
                        )

            # メインテキスト
            draw.text((x, y), line, font=font, fill=color)
            y += line_height

    def _wrap_text(self, text: str, font, max_width: float) -> list[str]:
        """テキストを最大幅で折り返す"""
        if not text:
            return []

        lines = []
        for paragraph in text.split("\n"):
            if not paragraph:
                lines.append("")
                continue

            current_line = ""
            for char in paragraph:
                test_line = current_line + char
                try:
                    # Pillow 9.2.0+
                    bbox = ImageDraw.Draw(Image.new("RGB", (1, 1))).textbbox(
                        (0, 0), test_line, font=font
                    )
                    test_width = bbox[2] - bbox[0]
                except Exception:
                    test_width = len(test_line) * (font.size if hasattr(font, 'size') else 12)

                if test_width > max_width and current_line:
                    lines.append(current_line)
                    current_line = char
                else:
                    current_line = test_line

            if current_line:
                lines.append(current_line)

        return lines


class VideoCreator:
    """ショート動画を生成するメインクラス"""

    def __init__(self, config: dict):
        self.config = config
        self.width = config.get("width", 1080)
        self.height = config.get("height", 1920)
        self.fps = config.get("fps", 30)
        self.tts_engine = TTSEngine(
            language=config.get("tts", {}).get("language", "ja"),
            speed=config.get("tts", {}).get("speed", 1.2),
        )
        self.text_renderer = TextRenderer(config)
        self.bg_colors = (
            config.get("background", {}).get("colors", ["#1a1a2e", "#16213e"])
        )

    def create(self, script: VideoScript, output_dir: str = "./output/videos") -> VideoFile:
        """台本から動画を生成"""
        from moviepy.editor import (
            AudioFileClip, CompositeAudioClip, CompositeVideoClip,
            ImageClip, concatenate_videoclips
        )

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        logger.info(f"動画生成開始: 「{script.title}」")

        with tempfile.TemporaryDirectory() as tmpdir:
            # Step 1: TTS 音声生成
            audio_path = os.path.join(tmpdir, "narration.mp3")
            logger.info("音声合成中...")
            self.tts_engine.synthesize(script.narration_text, audio_path)

            # Step 2: 音声クリップ作成
            audio_clip = AudioFileClip(audio_path)
            total_duration = audio_clip.duration

            # Step 3: シーンの動画クリップを作成
            logger.info("フレーム生成中...")
            clips = self._create_scene_clips(script, total_duration)

            # Step 4: クリップを連結
            video = concatenate_videoclips(clips, method="compose")
            video = video.set_audio(audio_clip)

            # Step 5: BGM 追加（設定が有効な場合）
            if self.config.get("bgm", {}).get("enabled") and self._bgm_exists():
                video = self._add_bgm(video)

            # Step 6: 書き出し
            timestamp = __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_title = sanitize_filename(script.title)
            output_path = os.path.join(output_dir, f"{timestamp}_{safe_title}.mp4")

            logger.info(f"動画エンコード中: {output_path}")
            video.write_videofile(
                output_path,
                fps=self.fps,
                codec="libx264",
                audio_codec="aac",
                temp_audiofile=os.path.join(tmpdir, "temp_audio.m4a"),
                remove_temp=True,
                verbose=False,
                logger=None,
            )

            # Step 7: サムネイル生成
            thumbnail_path = self._create_thumbnail(script, output_dir, timestamp, safe_title)

            file_size = os.path.getsize(output_path)
            logger.info(
                f"動画生成完了: {output_path} "
                f"({file_size / 1024 / 1024:.1f}MB, {total_duration:.1f}秒)"
            )

            return VideoFile(
                script=script,
                video_path=output_path,
                thumbnail_path=thumbnail_path,
                duration=total_duration,
                file_size=file_size,
            )

    def _create_scene_clips(self, script: VideoScript, total_duration: float) -> list:
        """各シーンの動画クリップを生成"""
        from moviepy.editor import ImageClip

        texts = script.on_screen_texts
        if not texts:
            texts = [script.hook] + script.main_content + [script.cta]

        n_scenes = len(texts)
        scene_duration = total_duration / n_scenes

        clips = []
        for i, text in enumerate(texts):
            progress = (i + 1) / n_scenes
            frame = self.text_renderer.render_frame(
                self.width, self.height, text,
                bg_colors=self.bg_colors,
                progress=progress,
            )

            # PIL Image → numpy array
            frame_array = np.array(frame)
            clip = ImageClip(frame_array, duration=scene_duration)
            clips.append(clip)

        return clips

    def _bgm_exists(self) -> bool:
        """BGMファイルが存在するか確認"""
        bgm_dir = Path("./assets/bgm")
        if bgm_dir.exists():
            bgm_files = list(bgm_dir.glob("*.mp3")) + list(bgm_dir.glob("*.wav"))
            return len(bgm_files) > 0
        return False

    def _add_bgm(self, video) -> object:
        """BGMを動画に追加"""
        from moviepy.editor import AudioFileClip, CompositeAudioClip
        import random

        bgm_dir = Path("./assets/bgm")
        bgm_files = list(bgm_dir.glob("*.mp3")) + list(bgm_dir.glob("*.wav"))

        if not bgm_files:
            return video

        bgm_path = str(random.choice(bgm_files))
        bgm_volume = self.config.get("bgm", {}).get("volume", 0.15)

        try:
            bgm = AudioFileClip(bgm_path).subclip(0, video.duration)
            bgm = bgm.volumex(bgm_volume)
            mixed_audio = CompositeAudioClip([video.audio, bgm])
            return video.set_audio(mixed_audio)
        except Exception as e:
            logger.warning(f"BGM追加エラー: {e}")
            return video

    def _create_thumbnail(
        self, script: VideoScript, output_dir: str, timestamp: str, safe_title: str
    ) -> str:
        """サムネイル画像を生成"""
        thumbnail_path = os.path.join(output_dir, f"{timestamp}_{safe_title}_thumb.jpg")

        frame = self.text_renderer.render_frame(
            self.width, self.height,
            script.title,
            bg_colors=self.bg_colors,
            subtitle=f"#{' #'.join(script.hashtags[:3])}",
        )

        # サムネイルサイズにリサイズ
        thumb = frame.resize((540, 960), Image.LANCZOS)
        thumb.save(thumbnail_path, "JPEG", quality=90)
        return thumbnail_path

    def preview_script(self, script: VideoScript) -> None:
        """台本の内容をコンソールに表示（動画生成前の確認用）"""
        from rich.console import Console
        from rich.panel import Panel
        from rich.table import Table

        console = Console()
        console.print(Panel(f"[bold cyan]{script.title}[/bold cyan]", title="動画台本"))

        table = Table(show_header=True)
        table.add_column("項目", style="bold")
        table.add_column("内容")

        table.add_row("ジャンル", script.genre)
        table.add_row("ターゲット", script.target_audience)
        table.add_row("推定時間", f"{script.estimated_duration}秒")
        table.add_row("フック", script.hook)

        for i, section in enumerate(script.main_content, 1):
            table.add_row(f"セクション{i}", section)

        table.add_row("CTA", script.cta)
        table.add_row("ハッシュタグ", " ".join(f"#{h}" for h in script.hashtags))

        console.print(table)
        console.print("\n[bold]ナレーション全文:[/bold]")
        console.print(script.narration_text)
