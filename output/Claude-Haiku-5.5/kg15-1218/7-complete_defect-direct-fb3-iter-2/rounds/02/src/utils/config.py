"""System configuration management."""

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {
    "compact": "紧凑",
    "standard": "标准",
    "expanded": "展开",
}


class ConfigManager:
    """Holds runtime settings such as the board display style."""

    DEFAULT_STYLE = "standard"

    def __init__(self):
        self._display_style = self.DEFAULT_STYLE

    @property
    def display_style(self):
        return self._display_style

    def get_display_style(self):
        return self._display_style

    def set_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        normalized = str(style).strip().lower()
        if normalized not in DISPLAY_STYLES:
            return False
        self._display_style = normalized
        return True

    def style_label(self):
        return DISPLAY_STYLE_NAMES.get(self._display_style, self._display_style)

    def reset(self):
        """Restore all settings to their default values."""
        self._display_style = self.DEFAULT_STYLE
