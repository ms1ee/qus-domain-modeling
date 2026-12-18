"""System configuration management (display style, profile limits, flush interval)."""

import json

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 20
MIN_PLAYER_PROFILES = 2
MAX_PLAYER_PROFILES_LIMIT = 100
DEFAULT_FLUSH_INTERVAL = 5
MIN_FLUSH_INTERVAL = 1
MAX_FLUSH_INTERVAL = 100


class ConfigManager:
    """Holds runtime configuration and supports serialisation to JSON."""

    def __init__(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.flush_interval = DEFAULT_FLUSH_INTERVAL

    def reset_to_default(self):
        """Restore every setting to its default value."""
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.flush_interval = DEFAULT_FLUSH_INTERVAL

    def set_display_style(self, style):
        """Set the board display style. Returns True when the style is valid."""
        style = str(style).strip().lower()
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return True

    def set_max_player_profiles(self, value):
        """Set the maximum number of stored player profiles."""
        if isinstance(value, int) and MIN_PLAYER_PROFILES <= value <= MAX_PLAYER_PROFILES_LIMIT:
            self.max_player_profiles = value
            return True
        return False

    def set_flush_interval(self, value):
        """Set how many moves are batched before the recovery cache is flushed."""
        if isinstance(value, int) and MIN_FLUSH_INTERVAL <= value <= MAX_FLUSH_INTERVAL:
            self.flush_interval = value
            return True
        return False

    def to_dict(self):
        return {
            "display_style": self.display_style,
            "max_player_profiles": self.max_player_profiles,
            "flush_interval": self.flush_interval,
        }

    def load_dict(self, data):
        """Load settings from a dictionary. Invalid values fall back to defaults."""
        if not isinstance(data, dict):
            return False
        self.reset_to_default()
        self.set_display_style(data.get("display_style", DEFAULT_DISPLAY_STYLE))
        self.set_max_player_profiles(data.get("max_player_profiles", DEFAULT_MAX_PLAYER_PROFILES))
        self.set_flush_interval(data.get("flush_interval", DEFAULT_FLUSH_INTERVAL))
        return True

    def to_json(self):
        return json.dumps(self.to_dict(), ensure_ascii=False)

    def from_json(self, text):
        try:
            data = json.loads(text)
        except (TypeError, ValueError):
            return False
        return self.load_dict(data)
