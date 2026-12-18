"""System configuration management: display style, profile limits and persistence."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_STORED_PROFILES = 10

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(_PROJECT_ROOT, "system_config.json")


class ConfigManager:
    """Holds system configuration and persists it to a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.board_display_style = DEFAULT_DISPLAY_STYLE
        self.max_stored_profiles = DEFAULT_MAX_STORED_PROFILES
        self.load()

    def load(self):
        """Load configuration from disk. Returns True if a file was read."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_display_style")
        if style in DISPLAY_STYLES:
            self.board_display_style = style
        max_profiles = data.get("max_stored_profiles")
        if isinstance(max_profiles, int) and not isinstance(max_profiles, bool) and max_profiles > 0:
            self.max_stored_profiles = max_profiles
        return True

    def save(self):
        """Persist configuration. Returns False if the file could not be written."""
        try:
            directory = os.path.dirname(self.config_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "board_display_style": self.board_display_style,
                        "max_stored_profiles": self.max_stored_profiles,
                    },
                    handle,
                    ensure_ascii=False,
                    indent=2,
                )
            return True
        except OSError:
            return False

    def get_board_display_style(self):
        return self.board_display_style

    def set_board_display_style(self, style):
        """Switch display style to 'compact', 'standard' or 'expanded'."""
        if style not in DISPLAY_STYLES:
            return False
        self.board_display_style = style
        self.save()
        return True

    def get_max_stored_profiles(self):
        return self.max_stored_profiles

    def reset_to_defaults(self):
        """Restore default configuration values and persist them."""
        self.board_display_style = DEFAULT_DISPLAY_STYLE
        self.max_stored_profiles = DEFAULT_MAX_STORED_PROFILES
        self.save()
