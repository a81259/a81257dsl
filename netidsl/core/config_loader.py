"""配置文件加载器（TOML-only）。"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any, Dict


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged: Dict[str, Any] = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_toml_file(path: Path) -> Dict[str, Any]:
    if path.suffix.lower() != ".toml":
        raise ValueError("Only .toml config files are supported.")
    with path.open("rb") as f:
        data = tomllib.load(f)
    if not isinstance(data, dict):
        raise ValueError("Config root must be a TOML table.")
    return data


def _load_path(path: Path) -> Dict[str, Any]:
    if path.is_dir():
        merged: Dict[str, Any] = {}
        for cfg_file in sorted(path.glob("*.toml")):
            merged = _deep_merge(merged, _load_toml_file(cfg_file))
        return merged
    if path.is_file():
        return _load_toml_file(path)
    raise FileNotFoundError("Config path not found: {0}".format(path))


def _to_toml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[{0}]".format(", ".join(_to_toml_scalar(v) for v in value))
    raise TypeError("Unsupported TOML scalar type: {0}".format(type(value).__name__))


def _dump_toml_table(data: Dict[str, Any], prefix: str = "") -> list[str]:
    lines: list[str] = []
    scalar_items = []
    table_items = []
    for key, value in data.items():
        if isinstance(value, dict):
            table_items.append((key, value))
        else:
            scalar_items.append((key, value))

    if prefix:
        lines.append("[{0}]".format(prefix))
    for key, value in scalar_items:
        lines.append("{0} = {1}".format(key, _to_toml_scalar(value)))

    for idx, (key, table) in enumerate(table_items):
        table_name = "{0}.{1}".format(prefix, key) if prefix else key
        if lines:
            lines.append("")
        lines.extend(_dump_toml_table(table, table_name))
        if idx != len(table_items) - 1:
            lines.append("")
    return lines


def load_config(config_path: str | None = None) -> dict:
    """加载 TOML 配置文件或目录。

    当 `config_path` 为空时返回空配置, 不注入仓库默认目录。
    """
    if not config_path:
        return {}
    return _load_path(Path(config_path))


def save_config(config_path: str, config: dict) -> None:
    """保存配置到 TOML 文件。"""
    out_path = Path(config_path)
    if out_path.suffix.lower() != ".toml":
        raise ValueError("Config output path must end with .toml")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(_dump_toml_table(config)).strip() + "\n"
    out_path.write_text(text, encoding="utf-8")


# 默认配置为空。运行时配置应在 Python 用例中显式设置。
DEFAULT_CONFIG: Dict[str, Any] = {}
