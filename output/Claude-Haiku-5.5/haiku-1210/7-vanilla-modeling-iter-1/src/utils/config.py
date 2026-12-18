"""System configuration persistence: board style, player limits and session state."""
import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
MAX_PLAYER_PROFILES = 10
CONFIG_ENV_VAR = "BOARD_GAME_CONFIG"


def default_config_path():
    """Return the configuration file path (overridable with an environment variable)."""
    env_path = os.environ.get(CONFIG_ENV_VAR)
    if env_path:
        return env_path
    return os.path.join(os.path.expanduser("~"), ".board_game_system", "config.json")


def _default_data():
    return {
        "board_style": DEFAULT_BOARD_STYLE,
        "unfinished_game_id": None,
    }


class ConfigManager:
    """Loads and stores system settings as a small JSON document."""

    def __init__(self, config_path=None):
        self.config_path = config_path or default_config_path()
        self._data = _default_data()
        self.load()

    def load(self):
        """Load settings from disk. Invalid or missing files fall back to defaults."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                stored = json.load(fh)
        except (OSError, ValueError):
            self._data = _default_data()
            return False
        if not isinstance(stored, dict):
            self._data = _default_data()
            return False
        data = _default_data()
        style = stored.get("board_style")
        if style in BOARD_STYLES:
            data["board_style"] = style
        game_id = stored.get("unfinished_game_id")
        if isinstance(game_id, int) and not isinstance(game_id, bool):
            data["unfinished_game_id"] = game_id
        self._data = data
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_board_style(self):
        return self._data["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._data["board_style"] = style
        return self.save()

    def get_max_player_profiles(self):
        return MAX_PLAYER_PROFILES

    def get_unfinished_game_id(self):
        return self._data["unfinished_game_id"]

    def set_unfinished_game_id(self, game_id):
        self._data["unfinished_game_id"] = game_id
        return self.save()

    def reset_to_defaults(self):
        self._data = _default_data()
        return self.save()
