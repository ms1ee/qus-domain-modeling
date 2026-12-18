import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "max_players": 20,
    "cache_batch_size": 5,
    "db_path": "battle_data.db",
}


class ConfigManager:
    """Stores system settings in a small JSON file (falls back to defaults)."""

    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join(os.getcwd(), "blackgame_config.json")
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
            if self.settings.get("board_style") not in BOARD_STYLES:
                self.settings["board_style"] = "standard"
            try:
                self.settings["max_players"] = int(self.settings["max_players"])
                self.settings["cache_batch_size"] = max(1, int(self.settings["cache_batch_size"]))
            except (TypeError, ValueError):
                self.settings["max_players"] = DEFAULT_SETTINGS["max_players"]
                self.settings["cache_batch_size"] = DEFAULT_SETTINGS["cache_batch_size"]
        return True

    def save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        return self.save()

    def get_board_style(self):
        style = self.settings.get("board_style", "standard")
        return style if style in BOARD_STYLES else "standard"

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
