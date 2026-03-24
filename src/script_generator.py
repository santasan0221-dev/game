"""
Script Generator Module
Google Gemini API を使ってバイラルパターンに基づいた動画台本を生成するモジュール。

無料枠:
  gemini-2.0-flash: 15 RPM / 1,500 RPD (無料)
"""
import json
import logging
import re
from datetime import datetime

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential

from .models import ViralPattern, VideoScript
from .utils import sanitize_filename

logger = logging.getLogger("auto_video")


SCRIPT_GENERATION_PROMPT = """あなたはTikTok・YouTubeショート・Instagram Reelsで
バズる動画の台本を作るプロのクリエイターです。

## バイラル分析データ
- ジャンル: {genre}
- フックスタイル: {hook_style}
- コンテンツタイプ: {content_type}
- 感情トリガー: {emotional_triggers}
- 成功の重要要素:
{key_elements}
- ターゲット層: {target_audience}
- 最適な動画時間: {optimal_duration}秒
- タイトルパターン: {title_pattern}
- CTAスタイル: {cta_style}

## リクエスト
テーマ「{theme}」について、上記のバイラルパターンを活用した
ショート動画の台本を生成してください。

## 要件
- 動画時間: {optimal_duration}秒以内
- 言語: 日本語
- トーン: {tone}
- ターゲット: {target_audience}

## 出力形式
以下のJSONのみを出力してください（前後に説明文・マークダウンを入れないこと）:
```json
{{
  "title": "動画タイトル（SNS投稿用、40文字以内）",
  "genre": "{genre}",
  "target_audience": "{target_audience}",
  "hook": "最初の3秒で言う言葉（視聴者を釘付けにする一言）",
  "main_content": [
    "セクション1: ポイント1の説明",
    "セクション2: ポイント2の説明",
    "セクション3: ポイント3の説明"
  ],
  "cta": "最後のコールトゥアクション（10秒以内で言える内容）",
  "hashtags": ["ハッシュタグ1", "ハッシュタグ2", "ハッシュタグ3", "shorts", "ショート"],
  "estimated_duration": 45,
  "narration_text": "フック。\\nポイント1の説明。\\nポイント2の説明。\\nポイント3の説明。\\nCTA。",
  "on_screen_texts": [
    "【フック】画面に表示するテキスト",
    "【ポイント1】画面に表示するテキスト",
    "【ポイント2】画面に表示するテキスト",
    "【ポイント3】画面に表示するテキスト",
    "【CTA】フォロー＆保存してね！"
  ]
}}
```

narration_textは実際にTTSで読み上げる全文です。自然な話し言葉で書いてください。
on_screen_textsは各シーンで画面に表示する字幕テキストです。
"""

THEME_SUGGESTION_PROMPT = """あなたはショート動画のコンテンツ戦略家です。

ジャンル「{genre}」で現在トレンドのテーマを{count}個提案してください。
各テーマは具体的で、{target_audience}が興味を持つ内容にしてください。

以下のJSONのみを出力してください:
{{
  "themes": [
    {{
      "theme": "テーマ名",
      "reason": "このテーマが刺さる理由",
      "hook_idea": "フックのアイデア"
    }}
  ]
}}"""


class ScriptGenerator:
    """Google Gemini API を使って動画台本を生成する"""

    def __init__(self, api_key: str, config: dict, model: str = "gemini-2.0-flash"):
        genai.configure(api_key=api_key)
        self.config = config
        self.model_name = model
        self.generation_config = genai.types.GenerationConfig(
            temperature=0.9,   # 台本は創造性高めに
            max_output_tokens=2048,
        )

    def _get_model(self) -> genai.GenerativeModel:
        return genai.GenerativeModel(
            model_name=self.model_name,
            generation_config=self.generation_config,
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def generate(self, pattern: ViralPattern, theme: str) -> VideoScript:
        """バイラルパターンとテーマから台本を生成"""
        logger.info(f"台本生成中: テーマ「{theme}」, ジャンル「{pattern.genre}」(model: {self.model_name})")

        key_elements_str = "\n".join(f"  - {e}" for e in pattern.key_elements)
        tone = self.config.get("script", {}).get("tone", "親しみやすく、テンポよく")

        prompt = SCRIPT_GENERATION_PROMPT.format(
            genre=pattern.genre,
            hook_style=pattern.hook_style,
            content_type=pattern.content_type,
            emotional_triggers="、".join(pattern.emotional_triggers),
            key_elements=key_elements_str,
            target_audience=pattern.target_audience,
            optimal_duration=pattern.optimal_duration,
            title_pattern=pattern.title_pattern,
            cta_style=pattern.cta_style,
            theme=theme,
            tone=tone,
        )

        model = self._get_model()
        response = model.generate_content(prompt)
        script = self._parse_response(response.text, pattern)

        logger.info(f"台本生成完了: 「{script.title}」({script.estimated_duration}秒)")
        return script

    def generate_batch(self, pattern: ViralPattern, themes: list[str]) -> list[VideoScript]:
        """複数テーマの台本を一括生成"""
        scripts = []
        for theme in themes:
            try:
                script = self.generate(pattern, theme)
                scripts.append(script)
            except Exception as e:
                logger.error(f"台本生成エラー (テーマ: {theme}): {e}")
        return scripts

    def suggest_themes(self, pattern: ViralPattern, count: int = 5) -> list[dict]:
        """トレンドテーマの提案"""
        logger.info(f"テーマ提案中: ジャンル「{pattern.genre}」")

        prompt = THEME_SUGGESTION_PROMPT.format(
            genre=pattern.genre,
            count=count,
            target_audience=pattern.target_audience,
        )

        model = self._get_model()
        response = model.generate_content(prompt)

        try:
            json_match = re.search(r'\{.*\}', response.text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                themes = data.get("themes", [])
                logger.info(f"{len(themes)}個のテーマを提案しました")
                return themes
        except (json.JSONDecodeError, AttributeError) as e:
            logger.warning(f"テーマ提案のパースエラー: {e}")

        return [
            {"theme": f"{pattern.genre}の豆知識", "reason": "実用的", "hook_idea": "知らないと損！"},
            {"theme": f"今すぐできる{pattern.genre}術", "reason": "即実践可能", "hook_idea": "たった3分でできる"},
        ]

    def _parse_response(self, text: str, pattern: ViralPattern) -> VideoScript:
        """Gemini のレスポンスを VideoScript に変換"""
        json_match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if not json_match:
            json_match = re.search(r'\{.*\}', text, re.DOTALL)

        if not json_match:
            logger.warning("台本JSONのパースに失敗しました。デフォルト台本を使用します。")
            return self._default_script(pattern)

        try:
            raw = json_match.group(1) if '```' in text else json_match.group()
            data = json.loads(raw)
            return VideoScript(
                title=data.get("title", "バイラル動画"),
                genre=data.get("genre", pattern.genre),
                target_audience=data.get("target_audience", pattern.target_audience),
                hook=data.get("hook", ""),
                main_content=data.get("main_content", []),
                cta=data.get("cta", pattern.cta_style),
                hashtags=data.get("hashtags", ["shorts", "ショート"]),
                estimated_duration=int(data.get("estimated_duration", pattern.optimal_duration)),
                narration_text=data.get("narration_text", ""),
                on_screen_texts=data.get("on_screen_texts", []),
            )
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning(f"台本パースエラー: {e}")
            return self._default_script(pattern)

    @staticmethod
    def _default_script(pattern: ViralPattern) -> VideoScript:
        return VideoScript(
            title=f"【{pattern.genre}】知らないと損する話",
            genre=pattern.genre,
            target_audience=pattern.target_audience,
            hook="これを知らないと絶対損します！",
            main_content=[
                "ポイント1: 重要な情報",
                "ポイント2: 実践的なアドバイス",
                "ポイント3: まとめ",
            ],
            cta="参考になったらフォロー＆保存してね！",
            hashtags=["shorts", "ショート", "知識", "ためになる"],
            estimated_duration=pattern.optimal_duration,
            narration_text="これを知らないと絶対損します！\nポイント1です。\nポイント2です。\nポイント3です。\n参考になったらフォロー＆保存してね！",
            on_screen_texts=[
                "知らないと損！",
                "ポイント1",
                "ポイント2",
                "ポイント3",
                "フォロー＆保存してね！",
            ],
        )

    def save_script(self, script: VideoScript, output_dir: str = "./output/scripts") -> str:
        """台本をJSONファイルとして保存"""
        import os
        from pathlib import Path

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_title = sanitize_filename(script.title)
        filepath = os.path.join(output_dir, f"{timestamp}_{safe_title}.json")

        data = {
            "title": script.title,
            "genre": script.genre,
            "target_audience": script.target_audience,
            "hook": script.hook,
            "main_content": script.main_content,
            "cta": script.cta,
            "hashtags": script.hashtags,
            "estimated_duration": script.estimated_duration,
            "narration_text": script.narration_text,
            "on_screen_texts": script.on_screen_texts,
            "created_at": script.created_at.isoformat(),
        }

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        logger.info(f"台本を保存しました: {filepath}")
        return filepath

    @classmethod
    def load_script(cls, filepath: str) -> VideoScript:
        """JSONファイルから台本を読み込む"""
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        return VideoScript(
            title=data["title"],
            genre=data["genre"],
            target_audience=data["target_audience"],
            hook=data["hook"],
            main_content=data["main_content"],
            cta=data["cta"],
            hashtags=data["hashtags"],
            estimated_duration=data["estimated_duration"],
            narration_text=data["narration_text"],
            on_screen_texts=data["on_screen_texts"],
            created_at=datetime.fromisoformat(data.get("created_at", datetime.now().isoformat())),
        )
