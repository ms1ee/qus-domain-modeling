"""Small formatting helpers used by the command line interface."""
import time


def format_timestamp(ts):
    """Format a Unix timestamp as a local date-time string."""
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def shorten(text, width):
    """Truncate text to the given width, adding an ellipsis when needed."""
    text = text or ""
    if len(text) <= width:
        return text
    return text[: max(0, width - 3)] + "..."
