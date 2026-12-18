"""System configuration: board display style and persistent runtime settings."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUNTIME_DIR = os.path.join(PROJECT_ROOT, "runtime")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


class ConfigManager:
    """Loads and stores system settings in a JSON file under the runtime directory."""

    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join(RUNTIME_DIR, "config.json")
        self._data = {"board_style": DEFAULT_BOARD_STYLE}
        self._load()

    def _load(self):
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    self._data.update(loaded)
            except (OSError, json.JSONDecodeError):
                pass
        if self._data.get("board_style") not in BOARD_STYLES:
            self._data["board_style"] = DEFAULT_BOARD_STYLE

    def save(self):
        folder = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(folder, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)

    def get_board_style(self):
        return self._data.get("board_style", DEFAULT_BOARD_STYLE)

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._data["board_style"] = style
        self.save()
        return True

    def get_db_path(self):
        return os.path.join(RUNTIME_DIR, "battle_data.db")

    def get_export_dir(self):
        return os.path.join(RUNTIME_DIR, "exports")

    def reset_to_defaults(self):
        self._data = {"board_style": DEFAULT_BOARD_STYLE}
        self.save()
