"""
Analyzer Module
Google Gemini API を使ってバイラル動画の成功要素を分析するモジュール。

無料枠:
  gemini-2.0-flash: 15 RPM / 1,500 RPD / 1M TPM (無料)
  gemini-1.5-pro:    2 RPM /    50 RPD / 32K TPM (無料)
"""
import json
import logging
import re

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential

from .models import ViralPost, ViralPattern
from .utils import format_number

logger = logging.getLogger("auto_video")


ANALYSIS_PROMPT = """あなたはショート動画のバイラル分析の専門家です。
以下のバイラル動画データを分析し、なぜこれらの動画が多くの視聴・エンゲージメントを獲得したのか、
その要素を詳しく分析してください。

## 分析対象の動画データ
{posts_data}

## 分析してください

1. **フック（掴み）のスタイル**: 最初の数秒でどのように視聴者を引きつけているか
2. **コンテンツタイプ**: 知識・エンタメ・感動・ハウツーなど
3. **テンポ・ペーシング**: 動画のリズムや情報密度
4. **感情トリガー**: 視聴者のどのような感情を刺激しているか
5. **成功の重要要素**: バイラルになった主な理由（上位5つ）
6. **ターゲット層**: どんな人々に刺さる内容か
7. **最適な動画時間**: このジャンルに最適な長さ（秒）
8. **タイトルのパターン**: 共通するタイトルの構造や言葉遣い
9. **CTAのスタイル**: フォロー/いいね/コメントへの誘導方法
10. **ジャンル**: このコンテンツの主なジャンル（1つ）

## 出力形式
必ず以下のJSONのみを出力してください（前後に説明文を入れないこと）:
```json
{{
  "hook_style": "疑問形で始まり、視聴者の好奇心を刺激する",
  "content_type": "知識・学び",
  "pacing": "速い（1秒ごとに新情報）",
  "emotional_triggers": ["好奇心", "驚き", "承認欲求"],
  "key_elements": [
    "最初3秒で「知らないと損」という危機感を演出",
    "具体的な数字でインパクトを出す",
    "テンポよい字幕で視聴者を引きつける",
    "意外性のある結論",
    "保存したくなる実用的な情報"
  ],
  "target_audience": "20代〜40代の向上心のある社会人",
  "optimal_duration": 45,
  "title_pattern": "「〇〇を知らないと損！」「99%が知らない〇〇」",
  "cta_style": "「保存して後で見返してね」「フォローで毎日役立つ情報」",
  "genre": "知識・ライフハック"
}}
```
"""


class ViralAnalyzer:
    """Google Gemini API を使ってバイラル要素を分析する"""

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash", temperature: float = 0.8):
        genai.configure(api_key=api_key)
        self.model_name = model
        self.generation_config = genai.types.GenerationConfig(
            temperature=temperature,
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
    def analyze(self, posts: list[ViralPost], genre_hint: str = "") -> ViralPattern:
        """バイラル投稿群を分析してパターンを抽出"""
        if not posts:
            raise ValueError("分析する投稿がありません")

        top_posts = sorted(posts, key=lambda p: p.view_count, reverse=True)[:10]
        posts_data = self._format_posts_for_analysis(top_posts)

        prompt = ANALYSIS_PROMPT.format(posts_data=posts_data)
        if genre_hint:
            prompt += f"\n\n注意: 特に「{genre_hint}」ジャンルの観点から分析してください。"

        logger.info(f"Gemini API で {len(top_posts)} 件の投稿を分析中... (model: {self.model_name})")

        model = self._get_model()
        response = model.generate_content(prompt)
        pattern = self._parse_response(response.text)

        logger.info(f"分析完了: ジャンル={pattern.genre}, 最適時間={pattern.optimal_duration}秒")
        return pattern

    def analyze_single_post(self, post: ViralPost) -> dict:
        """単一の投稿を詳細分析"""
        prompt = f"""以下のショート動画を分析し、バイラルになった理由を3点で説明してください。

タイトル: {post.title}
説明: {post.description}
視聴回数: {format_number(post.view_count)}
エンゲージメント率: {post.engagement_rate:.2f}%
動画時間: {post.duration}秒
プラットフォーム: {post.platform.value}

以下のJSONのみを出力してください:
{{
  "viral_reasons": ["理由1", "理由2", "理由3"],
  "key_phrase": "この動画の核心フレーズ",
  "replication_tips": "このスタイルを参考にする際のアドバイス"
}}"""

        model = self._get_model()
        response = model.generate_content(prompt)

        try:
            json_match = re.search(r'\{.*\}', response.text, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except (json.JSONDecodeError, AttributeError):
            pass

        return {"viral_reasons": [], "key_phrase": "", "replication_tips": ""}

    def _format_posts_for_analysis(self, posts: list[ViralPost]) -> str:
        lines = []
        for i, post in enumerate(posts, 1):
            lines.append(f"""
### 動画 {i} ({post.platform.value})
- タイトル: {post.title}
- 説明: {post.description[:200]}
- 視聴回数: {format_number(post.view_count)}
- いいね: {format_number(post.like_count)}
- コメント: {format_number(post.comment_count)}
- エンゲージメント率: {post.engagement_rate:.2f}%
- 動画時間: {post.duration}秒
- ハッシュタグ: {', '.join(f'#{h}' for h in post.hashtags[:5])}
""")
        return "\n".join(lines)

    def _parse_response(self, text: str) -> ViralPattern:
        """Gemini のレスポンスを ViralPattern に変換"""
        # ```json ... ``` ブロックを抽出
        json_match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if not json_match:
            json_match = re.search(r'\{.*\}', text, re.DOTALL)

        if not json_match:
            logger.warning("JSONのパースに失敗。デフォルト値を使用します。")
            return self._default_pattern()

        try:
            raw = json_match.group(1) if '```' in text else json_match.group()
            data = json.loads(raw)
            return ViralPattern(
                hook_style=data.get("hook_style", "疑問形で始まる"),
                content_type=data.get("content_type", "知識・学び"),
                pacing=data.get("pacing", "中程度"),
                emotional_triggers=data.get("emotional_triggers", ["好奇心", "驚き"]),
                key_elements=data.get("key_elements", []),
                target_audience=data.get("target_audience", "20代〜40代"),
                optimal_duration=int(data.get("optimal_duration", 45)),
                title_pattern=data.get("title_pattern", ""),
                cta_style=data.get("cta_style", "フォローお願いします"),
                genre=data.get("genre", "知識・ライフハック"),
            )
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning(f"JSONパースエラー: {e}。デフォルト値を使用します。")
            return self._default_pattern()

    @staticmethod
    def _default_pattern() -> ViralPattern:
        return ViralPattern(
            hook_style="疑問形で始まり、視聴者の好奇心を刺激する",
            content_type="知識・学び",
            pacing="速い",
            emotional_triggers=["好奇心", "驚き", "承認欲求"],
            key_elements=[
                "最初3秒で強いフックを作る",
                "具体的な数字を使う",
                "実用的な情報を提供する",
                "テンポよく進める",
                "保存したくなる内容にする",
            ],
            target_audience="20代〜40代の向上心のある日本人",
            optimal_duration=45,
            title_pattern="「〇〇を知らないと損！」",
            cta_style="「保存して後で見返してね」",
            genre="知識・ライフハック",
        )
