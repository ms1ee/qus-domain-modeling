"""Persistent system configuration: display style, unfinished battle and profile limits."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "system_config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Loads and saves system settings as a small JSON document."""

    def __init__(self, config_path=None):
        self.config_path = (
            config_path
            or os.environ.get("BOARD_GAME_CONFIG")
            or DEFAULT_CONFIG_PATH
        )
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.unfinished_battle_id = None
        self.load()

    def load(self):
        """Load settings from disk. Returns False when the file is missing or invalid."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("displayStyle")
        if style in DISPLAY_STYLES:
            self.display_style = style
        max_profiles = data.get("maxPlayerProfiles")
        if isinstance(max_profiles, int) and max_profiles > 0:
            self.max_player_profiles = max_profiles
        battle_id = data.get("unfinishedBattleId")
        self.unfinished_battle_id = str(battle_id) if battle_id not in (None, "") else None
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        data = {
            "displayStyle": self.display_style,
            "maxPlayerProfiles": self.max_player_profiles,
            "unfinishedBattleId": self.unfinished_battle_id,
        }
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def set_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def set_unfinished_battle_id(self, battle_id):
        self.unfinished_battle_id = None if battle_id is None else str(battle_id)
        self.save()

    def clear_unfinished_battle_id(self, battle_id=None):
        """Clear the unfinished battle marker, optionally only if it matches battle_id."""
        if battle_id is not None and self.unfinished_battle_id != str(battle_id):
            return
        self.unfinished_battle_id = None
        self.save()

    def reset_to_defaults(self):
        """Restore default settings and save them."""
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.unfinished_battle_id = None
        return self.save()
