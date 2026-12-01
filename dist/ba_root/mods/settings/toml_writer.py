# Released under the MIT License. See LICENSE for details.
"""Pure snake_case TOML serializer with comments and schema-driven documentation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .schema import TOP_LEVEL_SCHEMA, TABLE_DESCRIPTIONS, FieldMeta


def _format_value(val: Any) -> str:
    """Format a Python scalar value to valid TOML representation."""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, str):
        escaped = val.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{escaped}"'
    if isinstance(val, list):
        if not val:
            return "[]"
        if len(val) > 2 or any("\n" in str(x) or len(str(x)) > 30 for x in val):
            formatted_items = [f"  {_format_value(x)}" for x in val]
            return "[\n" + ",\n".join(formatted_items) + ",\n]"
        return "[" + ", ".join(_format_value(x) for x in val) + "]"
    if isinstance(val, dict):
        inner = ", ".join(f"{_quote_key_if_needed(k)} = {_format_value(v)}" for k, v in val.items())
        return f"{{ {inner} }}"
    return f'"{val}"'


def _quote_key_if_needed(key: str) -> str:
    """Quote a TOML key if it contains spaces, dashes, or non-identifier characters."""
    if any(c in key for c in " -/\\.") or not key.isidentifier():
        escaped = key.replace('"', '\\"')
        return f'"{escaped}"'
    return key


def dump_toml_with_comments(data: Dict[str, Any]) -> str:
    """Serialize a settings dictionary into human-readable TOML with comments."""
    lines: List[str] = [
        "# =============================================================================",
        "# BombSquad Community Server (BCSv2) Configuration",
        "# =============================================================================",
        "# This file defines all server and mod settings in TOML format.",
        "# All keys strictly follow snake_case naming conventions.",
        "# Lines beginning with '#' are comments explaining allowed values and purpose.",
        "# You can edit this file directly, or use the Web API (/api/server-settings).",
        "# =============================================================================",
        "",
        "# -----------------------------------------------------------------------------",
        "# General & Server Settings",
        "# -----------------------------------------------------------------------------",
    ]

    scalars: Dict[str, Any] = {}
    tables: Dict[str, Dict[str, Any]] = {}

    for k, v in data.items():
        if isinstance(v, dict):
            tables[k] = v
        else:
            scalars[k] = v

    for k, v in scalars.items():
        meta: Optional[FieldMeta] = TOP_LEVEL_SCHEMA.get(k)
        if meta:
            lines.append(f"# {meta.description}")
            if meta.choices:
                lines.append(f"# Allowed values: {meta.choices}")
            if meta.min_value is not None or meta.max_value is not None:
                bounds = []
                if meta.min_value is not None:
                    bounds.append(f"min: {meta.min_value}")
                if meta.max_value is not None:
                    bounds.append(f"max: {meta.max_value}")
                lines.append(f"# Range: {', '.join(bounds)}")
        lines.append(f"{_quote_key_if_needed(k)} = {_format_value(v)}")
        lines.append("")

    for section_name, table_dict in sorted(tables.items()):
        lines.append("# -----------------------------------------------------------------------------")
        desc = TABLE_DESCRIPTIONS.get(section_name, "")
        if desc:
            lines.append(f"# {desc}")
        lines.append(f"[{_quote_key_if_needed(section_name)}]")

        sub_tables: Dict[str, Dict[str, Any]] = {}
        for k, v in table_dict.items():
            if isinstance(v, dict):
                sub_tables[k] = v
            else:
                lines.append(f"{_quote_key_if_needed(k)} = {_format_value(v)}")

        for sub_name, sub_dict in sub_tables.items():
            lines.append("")
            lines.append(f"[{_quote_key_if_needed(section_name)}.{_quote_key_if_needed(sub_name)}]")
            for sk, sv in sub_dict.items():
                if isinstance(sv, dict):
                    sub_sub = ", ".join(f"{_quote_key_if_needed(ssk)} = {_format_value(ssv)}" for ssk, ssv in sv.items())
                    lines.append(f"{_quote_key_if_needed(sk)} = {{ {sub_sub} }}")
                else:
                    lines.append(f"{_quote_key_if_needed(sk)} = {_format_value(sv)}")

        lines.append("")

    return "\n".join(lines).strip() + "\n"
