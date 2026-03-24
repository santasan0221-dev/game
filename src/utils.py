"""Utility functions for the Auto Short Video Generator."""
import os
import yaml
import logging
from pathlib import Path
from datetime import datetime
from typing import Any
from dotenv import load_dotenv
from rich.console import Console
from rich.logging import RichHandler

load_dotenv()
console = Console()


def setup_logging(log_dir: str = "./output/logs") -> logging.Logger:
    """ロギングの設定"""
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    log_file = Path(log_dir) / f"pipeline_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[
            RichHandler(console=console, rich_tracebacks=True),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )
    return logging.getLogger("auto_video")


def load_config(config_path: str = "config.yaml") -> dict[str, Any]:
    """設定ファイルの読み込み (ローカル設定で上書き)"""
    base_config_path = Path(config_path)
    local_config_path = Path(config_path.replace(".yaml", ".local.yaml"))

    if not base_config_path.exists():
        raise FileNotFoundError(f"設定ファイルが見つかりません: {config_path}")

    with open(base_config_path, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # ローカル設定で上書き
    if local_config_path.exists():
        with open(local_config_path, encoding="utf-8") as f:
            local_config = yaml.safe_load(f)
        config = deep_merge(config, local_config)

    # 環境変数の展開
    config = expand_env_vars(config)
    return config


def deep_merge(base: dict, override: dict) -> dict:
    """辞書を深くマージする"""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def expand_env_vars(config: Any) -> Any:
    """設定値内の環境変数を展開する"""
    if isinstance(config, dict):
        return {k: expand_env_vars(v) for k, v in config.items()}
    elif isinstance(config, list):
        return [expand_env_vars(item) for item in config]
    elif isinstance(config, str):
        # ${VAR_NAME} 形式の環境変数を展開
        import re
        pattern = r'\$\{([^}]+)\}'
        def replacer(match):
            var_name = match.group(1)
            return os.environ.get(var_name, match.group(0))
        return re.sub(pattern, replacer, config)
    return config


def sanitize_filename(name: str) -> str:
    """ファイル名として使用できない文字を除去"""
    import re
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = re.sub(r'\s+', '_', name)
    return name[:100]  # 最大100文字


def format_number(n: int) -> str:
    """数値を読みやすい形式にフォーマット"""
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    elif n >= 1_000:
        return f"{n/1_000:.1f}K"
    return str(n)
