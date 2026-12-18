"""System configuration management for the board game application."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
DEFAULT_MAX_PLAYERS = 20


class ConfigManager:
    """Holds runtime configuration such as the board display style."""

    def __init__(self):
        self._board_display_style = DEFAULT_BOARD_STYLE
        self._max_players = DEFAULT_MAX_PLAYERS

    def get_board_display_style(self):
        return self._board_display_style

    def set_board_display_style(self, style):
        normalized = (style or "").strip().lower()
        if normalized not in BOARD_STYLES:
            return False
        self._board_display_style = normalized
        return True

    def get_max_players(self):
        return self._max_players

    def set_max_players(self, value):
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            self._max_players = value
            return True
        return False

    def reset_to_defaults(self):
        self._board_display_style = DEFAULT_BOARD_STYLE
        self._max_players = DEFAULT_MAX_PLAYERS

    def load(self, path):
        if not path or not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        self.set_board_display_style(data.get("boardDisplayStyle", DEFAULT_BOARD_STYLE))
        self.set_max_players(data.get("maxPlayers", DEFAULT_MAX_PLAYERS))
        return True

    def save(self, path):
        if not path:
            return False
        directory = os.path.dirname(path)
        try:
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "boardDisplayStyle": self._board_display_style,
                        "maxPlayers": self._max_players,
                    },
                    fh,
                    ensure_ascii=False,
                    indent=2,
                )
        except OSError:
            return False
        return True
