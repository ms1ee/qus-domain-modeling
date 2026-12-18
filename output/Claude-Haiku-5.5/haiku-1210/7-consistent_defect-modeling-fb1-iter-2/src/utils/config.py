"""System configuration (board display style, profile limits and related settings).

Settings are held in memory and start from defaults on every construction, so
configuration never leaks between sessions. Unfinished battles are persisted by
the database layer instead."""

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "display_style": "standard",
    "max_player_profiles": 10,
}


class ConfigManager:
    """Holds board display style and other system settings."""

    def __init__(self):
        self._settings = dict(DEFAULT_SETTINGS)

    def save(self):
        return True

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        return True

    def get_display_style(self):
        return self._settings["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        return self.set("display_style", style)

    def get_max_player_profiles(self):
        return self._settings["max_player_profiles"]

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        return True
