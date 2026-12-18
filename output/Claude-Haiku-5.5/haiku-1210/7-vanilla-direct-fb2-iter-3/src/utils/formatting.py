"""Small formatting helpers shared by the UI and game modules."""
import time


def format_timestamp(ts):
    """Format a Unix timestamp for display; returns '-' for empty values."""
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
