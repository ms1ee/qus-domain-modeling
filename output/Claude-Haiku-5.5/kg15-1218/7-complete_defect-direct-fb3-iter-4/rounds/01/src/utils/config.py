"""System configuration persisted as JSON."""

import json
import os
from typing import Any, Dict, Optional

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_CONFIG: Dict[str, Any] = {"board_style": "standard", "hint_enabled": True}


def _default_config_path() -> str:
    project_root = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    return os.path.join(project_root, "data", "config.json")


class ConfigManager:
    """Holds display and system settings."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        self.config_path = config_path or _default_config_path()
        self._settings: Dict[str, Any] = dict(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            self._settings.update(data)
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_CONFIG["board_style"]

    def save(self) -> None:
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._settings, handle, ensure_ascii=False, indent=2)

    def get(self, key: str, default: Any = None) -> Any:
        return self._settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._settings[key] = value

    @property
    def board_style(self) -> str:
        return self._settings.get("board_style", DEFAULT_CONFIG["board_style"])

    def set_board_style(self, style: str) -> bool:
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def reset_to_defaults(self) -> None:
        self._settings = dict(DEFAULT_CONFIG)
