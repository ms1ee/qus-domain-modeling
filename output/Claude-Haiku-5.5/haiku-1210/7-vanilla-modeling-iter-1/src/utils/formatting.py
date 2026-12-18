"""Display formatting helpers."""
import time


def format_timestamp(timestamp):
    """Format a Unix timestamp as a local time string."""
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))
