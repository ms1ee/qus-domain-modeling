"""Display helpers shared by the board renderers and the lobby."""
import time

BOARD_STYLES = ("compact", "standard", "expanded")
STYLE_NAMES_CN = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def cell_separator(style):
    """Return the separator placed between board cells for a display style."""
    if style == "compact":
        return ""
    if style == "expanded":
        return "  "
    return " "


def format_time(timestamp):
    """Format a Unix timestamp for display."""
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))
