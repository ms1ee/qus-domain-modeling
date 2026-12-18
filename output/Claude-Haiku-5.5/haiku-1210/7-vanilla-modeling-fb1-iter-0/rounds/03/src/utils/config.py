"""System configuration management (board style, profile limit, default state)."""

import json
import os

DEFAULT_BOARD_STYLE = "standard"
BOARD_STYLES = ("compact", "standard", "expanded")
MAX_PLAYER_PROFILES = 10
DEFAULT_CONFIG_PATH = "board_game_config.json"


class ConfigManager:
    """Holds system-level settings.

    Settings are kept in memory and can be persisted to a small JSON file.
    Battle and player data are stored in the SQLite database instead.
    """

    def __init__(self):
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_player_profiles = MAX_PLAYER_PROFILES

    @property
    def is_default_state(self):
        """True when every setting holds its default value."""
        return (self.board_style == DEFAULT_BOARD_STYLE
                and self.max_player_profiles == MAX_PLAYER_PROFILES)

    def set_board_style(self, style):
        """Switch the board display style. Returns False for unknown styles."""
        style = (style or "").strip().lower()
        if style not in BOARD_STYLES:
            return False
        self.board_style = style
        return True

    def reset_to_defaults(self):
        """Restore every setting to its default value."""
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_player_profiles = MAX_PLAYER_PROFILES

    def save(self, path=DEFAULT_CONFIG_PATH):
        """Persist settings to a JSON file. Returns True on success."""
        data = {
            "board_style": self.board_style,
            "max_player_profiles": self.max_player_profiles,
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def load(self, path=DEFAULT_CONFIG_PATH):
        """Load settings from a JSON file. Missing or broken files keep defaults."""
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        self.set_board_style(data.get("board_style", DEFAULT_BOARD_STYLE))
        profiles = data.get("max_player_profiles", MAX_PLAYER_PROFILES)
        if isinstance(profiles, int) and profiles > 0:
            self.max_player_profiles = profiles
        return True
