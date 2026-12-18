"""Shared helpers for board games: rendering, input handling and battle recording."""

import time

from utils.config import DISPLAY_STYLES

FLUSH_INTERVAL = 5
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


def normalize_style(style):
    return style if style in DISPLAY_STYLES else "standard"


def render_matrix(cells, row_labels, col_labels, style):
    """Render a grid of single-character cells with row and column labels."""
    style = normalize_style(style)
    sep = SEPARATORS[style]
    label_width = max(len(label) for label in row_labels) if row_labels else 1
    lines = [" " * (label_width + 1) + sep.join(col_labels)]
    for index, row in enumerate(cells):
        lines.append(f"{row_labels[index]:>{label_width}} " + sep.join(row))
        if style == "expanded" and index < len(cells) - 1:
            lines.append("")
    return "\n".join(lines)


def read_input(prompt):
    """Read a line of user input. EOFError / KeyboardInterrupt propagate to the lobby."""
    return input(prompt).strip()


def format_timestamp(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(timestamp)))


class BattleRecorder:
    """Caches moves and flushes them to the database every FLUSH_INTERVAL moves."""

    def __init__(self, db_manager, game_id, flush_interval=FLUSH_INTERVAL):
        self.db = db_manager
        self.game_id = game_id
        self.flush_interval = flush_interval
        self.flushed_count = 0

    def sync(self, entries, force=False):
        """entries: list of (player_id, coordinate). Returns True if a flush happened."""
        count = len(entries)
        if force or count < self.flushed_count or count - self.flushed_count >= self.flush_interval:
            self.db.save_moves(self.game_id, entries)
            self.flushed_count = count
            return True
        return False
