import os
from pathlib import Path
from typing import Any, Dict
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SETTINGS_PATH = Path(__file__).resolve().parent / "settings.yaml"


def load_settings(settings_path: Path = DEFAULT_SETTINGS_PATH) -> Dict[str, Any]:
    with open(settings_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # Allow environment variable overrides
    cfg["retrieval"]["embedder_backend"] = os.getenv(
        "EMBEDDER_BACKEND", cfg["retrieval"]["embedder_backend"]
    )
    cfg["retrieval"]["reranker_backend"] = os.getenv(
        "RERANKER_BACKEND", cfg["retrieval"]["reranker_backend"]
    )
    cfg["verification"]["nli_backend"] = os.getenv(
        "NLI_BACKEND", cfg["verification"]["nli_backend"]
    )
    return cfg


def resolve_path(rel_or_abs: str) -> Path:
    p = Path(rel_or_abs)
    return p if p.is_absolute() else PROJECT_ROOT / p
