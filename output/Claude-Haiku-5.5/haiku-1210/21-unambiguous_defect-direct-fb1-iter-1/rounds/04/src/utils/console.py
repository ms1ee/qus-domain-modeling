"""Terminal helpers: ANSI colors and plain-text table formatting."""

import os
import sys
from typing import Optional, Sequence

RESET = "\033[0m"
_ANSI_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}
# Colors assigned by prize order: first, second, third prize; others use default.
PRIZE_COLORS = ("red", "blue", "green")

_vt_initialized = False


def _enable_ansi() -> None:
    """Enable ANSI escape handling on Windows consoles (once)."""
    global _vt_initialized
    if not _vt_initialized:
        _vt_initialized = True
        if os.name == "nt":
            os.system("")


def colorize(text: str, color: Optional[str] = None) -> str:
    """Return text wrapped in ANSI color codes when writing to a terminal."""
    if color is None or color not in _ANSI_CODES:
        return text
    if not sys.stdout.isatty():
        return text
    _enable_ansi()
    return f"{_ANSI_CODES[color]}{text}{RESET}"


def prize_color(index: int) -> Optional[str]:
    """Return the color name for a prize at the given zero-based position."""
    if 0 <= index < len(PRIZE_COLORS):
        return PRIZE_COLORS[index]
    return None


def format_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    """Format headers and rows as a plain-text aligned table."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def fmt(cells: Sequence[str]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    lines = [fmt([str(h) for h in headers]), "  ".join("-" * w for w in widths)]
    lines.extend(fmt(row) for row in str_rows)
    return "\n".join(lines)
