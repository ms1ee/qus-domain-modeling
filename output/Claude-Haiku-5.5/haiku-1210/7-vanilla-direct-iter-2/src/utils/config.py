"""System configuration management (display styles and runtime settings)."""

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Holds runtime settings for the application.

    Settings are kept in memory; persistent battle state is stored by the
    database layer.
    """

    def __init__(self):
        self._defaults = {"display_style": DEFAULT_DISPLAY_STYLE}
        self._settings = dict(self._defaults)

    def get(self, key, default=None):
        """Return the value of a setting, or default if it is not set."""
        return self._settings.get(key, default)

    def set(self, key, value):
        """Store a setting value."""
        self._settings[key] = value

    def get_display_style(self):
        """Return the current board display style name."""
        style = self._settings.get("display_style", DEFAULT_DISPLAY_STYLE)
        if style not in DISPLAY_STYLES:
            return DEFAULT_DISPLAY_STYLE
        return style

    def set_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        normalized = str(style).strip().lower()
        if normalized not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = normalized
        return True

    def all_settings(self):
        """Return a copy of all settings."""
        return dict(self._settings)

    def reset_to_defaults(self):
        """Restore all settings to their default values."""
        self._settings = dict(self._defaults)
