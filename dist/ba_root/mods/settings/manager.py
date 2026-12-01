# Released under the MIT License. See LICENSE for details.
"""Pure snake_case settings manager without legacy conversion."""

from __future__ import annotations

import os
import tomllib
import datetime
from typing import Any, Dict, Optional

try:
    import _babase
except ImportError:
    _babase = None

from .schema import TOP_LEVEL_SCHEMA, TABLE_DESCRIPTIONS
from .toml_writer import dump_toml_with_comments


def _get_base_dir() -> str:
    if _babase is not None and hasattr(_babase, "env"):
        return _babase.env().get("python_directory_user") or "."
    mods_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return mods_dir


def get_toml_path() -> str:
    return os.path.join(_get_base_dir(), "setting.toml")


def get_json_path() -> str:
    return os.path.join(_get_base_dir(), "setting.json")


class SettingsManager:
    """Singleton manager for reading, writing, validating, and serving settings."""

    _instance: Optional[SettingsManager] = None

    def __init__(self) -> None:
        self._cached_dict: Optional[Dict[str, Any]] = None

    @classmethod
    def get(cls) -> SettingsManager:
        if cls._instance is None:
            cls._instance = SettingsManager()
        return cls._instance

    def clear_cache(self) -> None:
        self._cached_dict = None

    def load_raw(self) -> Dict[str, Any]:
        """Load settings dictionary directly from setting.toml."""
        toml_path = get_toml_path()
        if os.path.exists(toml_path):
            with open(toml_path, "rb") as f:
                return tomllib.load(f)

        # Fallback to defaults/config.toml
        default_toml = os.path.join(_get_base_dir(), "defaults", "config.toml")
        if os.path.exists(default_toml):
            with open(default_toml, "rb") as f:
                return tomllib.load(f)

        return {}

    def get_settings(self) -> Dict[str, Any]:
        """Return the cached settings dictionary."""
        if self._cached_dict is None:
            self._cached_dict = self.load_raw()
        return self._cached_dict

    def validate_and_normalize(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate input payload against schema rules."""
        clean = dict(data)

        # Night mode time checks
        auto_night = clean.get("auto_night_mode")
        if isinstance(auto_night, dict):
            start = auto_night.get("start_time", "18:30")
            end = auto_night.get("end_time", "06:00")
            if not self._is_valid_time(start) or not self._is_valid_time(end):
                auto_night["start_time"] = "18:30"
                auto_night["end_time"] = "06:00"

        # Validate scalars against schema
        for key, val in list(clean.items()):
            meta = TOP_LEVEL_SCHEMA.get(key)
            if meta:
                clean[key] = meta.validate(val)

        return clean

    @staticmethod
    def _is_valid_time(time_string: str, time_format: str = "%H:%M") -> bool:
        try:
            datetime.datetime.strptime(str(time_string), time_format)
            return True
        except ValueError:
            return False

    def save(self, data: Dict[str, Any]) -> None:
        """Save settings dictionary to setting.toml with comments and refresh cache."""
        validated = self.validate_and_normalize(data)
        toml_content = dump_toml_with_comments(validated)
        toml_path = get_toml_path()

        with open(toml_path, "w", encoding="utf-8") as f:
            f.write(toml_content)

        self.clear_cache()

    def get_full_schema(self) -> Dict[str, Any]:
        """Generate comprehensive JSON schema for web browser / REST API."""
        properties: Dict[str, Any] = {}
        for key, meta in TOP_LEVEL_SCHEMA.items():
            properties[key] = meta.to_schema_dict()

        for section, desc in TABLE_DESCRIPTIONS.items():
            properties[section] = {
                "type": "object",
                "title": section.replace("_", " ").title(),
                "description": desc,
                "category": "Sections",
            }

        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "BCS Server Settings Schema",
            "type": "object",
            "properties": properties,
        }
