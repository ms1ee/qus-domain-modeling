"""System configuration persistence (display style, unfinished battle state)."""
import json
from datetime import datetime

DEFAULT_CONFIG_PATH = "battle_config.json"
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Stores system settings in a small JSON file and restores them on startup."""

    def __init__(self, path=None):
        self.path = path or DEFAULT_CONFIG_PATH
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.last_battle_id = None
        self.last_updated_at = None
        self.load()

    def load(self):
        """Load settings from disk. Missing or corrupt files fall back to defaults."""
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        battle_id = data.get("last_battle_id")
        self.last_battle_id = battle_id if isinstance(battle_id, int) else None
        self.last_updated_at = data.get("last_updated_at")

    def save(self):
        """Persist settings to disk. Returns True on success."""
        self.last_updated_at = datetime.now().isoformat(timespec="seconds")
        data = {
            "display_style": self.display_style,
            "last_battle_id": self.last_battle_id,
            "last_updated_at": self.last_updated_at,
        }
        try:
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        """Switch board display style. Returns True if the style was accepted and saved."""
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return self.save()

    def set_unfinished_battle(self, battle_id):
        """Record (or clear with None) the battle that is unfinished at exit time."""
        self.last_battle_id = battle_id
        self.save()

    def get_unfinished_battle(self):
        return self.last_battle_id

    def reset(self):
        """Restore default configuration. Returns True if saved successfully."""
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.last_battle_id = None
        return self.save()
