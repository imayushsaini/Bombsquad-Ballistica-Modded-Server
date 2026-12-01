"""Module to access and update server settings.

Reads and writes TOML format with strict snake_case naming.
"""

# ba_meta require api 9

from __future__ import annotations

from typing import Any, Dict

from settings.manager import SettingsManager, get_toml_path

SETTINGS_PATH = get_toml_path()


def get_settings_data() -> Dict[str, Any]:
    """Returns the settings dictionary related to the server."""
    return SettingsManager.get().get_settings()


def refresh_cache() -> None:
    """Clear and reload the cached settings."""
    SettingsManager.get().clear_cache()
    get_settings_data()


def commit(data: Dict[str, Any]) -> None:
    """Commits the data into the TOML settings file.

    Parameters
    ----------
    data : dict
        Settings data dictionary to be saved.
    """
    SettingsManager.get().save(data)
    refresh_cache()


def get_settings_schema() -> Dict[str, Any]:
    """Returns the JSON schema describing all setting options, types, and allowed values."""
    return SettingsManager.get().get_full_schema()
