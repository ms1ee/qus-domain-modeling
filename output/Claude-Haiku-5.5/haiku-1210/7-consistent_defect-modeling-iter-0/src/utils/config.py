"""System configuration and persisted system state."""
from __future__ import annotations

import json
import os
import time

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_CONFIG_PATH = os.path.join(_PROJECT_ROOT, "data", "config.json")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class ConfigManager:
    """Holds system configuration and the last-exit state, persisted as JSON."""

    DEFAULT_MAX_PLAYER_PROFILES = 10
    DEFAULT_DISPLAY_STYLE = "standard"

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.max_player_profiles = self.DEFAULT_MAX_PLAYER_PROFILES
        self.display_style = self.DEFAULT_DISPLAY_STYLE
        self.last_exit_time = None
        self.has_unfinished_battle = False
        self.load()

    def load(self):
        """Load configuration from disk; keep defaults when the file is missing or invalid."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        max_profiles = data.get("max_player_profiles")
        if isinstance(max_profiles, int) and max_profiles > 0:
            self.max_player_profiles = max_profiles
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        last_exit = data.get("last_exit_time")
        if isinstance(last_exit, (int, float)):
            self.last_exit_time = float(last_exit)
        self.has_unfinished_battle = bool(data.get("has_unfinished_battle", False))

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "max_player_profiles": self.max_player_profiles,
            "display_style": self.display_style,
            "last_exit_time": self.last_exit_time,
            "has_unfinished_battle": self.has_unfinished_battle,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)

    def set_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self._safe_save()
        return True

    def cycle_display_style(self):
        """Switch to the next display style and return its name."""
        index = DISPLAY_STYLES.index(self.display_style) if self.display_style in DISPLAY_STYLES else 0
        self.display_style = DISPLAY_STYLES[(index + 1) % len(DISPLAY_STYLES)]
        self._safe_save()
        return self.display_style

    def mark_exit(self, has_unfinished_battle):
        """Record the time and whether an unfinished battle exists at exit."""
        self.last_exit_time = time.time()
        self.has_unfinished_battle = bool(has_unfinished_battle)
        self._safe_save()

    def reset(self):
        """Restore default configuration and state."""
        self.max_player_profiles = self.DEFAULT_MAX_PLAYER_PROFILES
        self.display_style = self.DEFAULT_DISPLAY_STYLE
        self.last_exit_time = None
        self.has_unfinished_battle = False
        self._safe_save()

    def _safe_save(self):
        try:
            self.save()
        except OSError:
            pass
