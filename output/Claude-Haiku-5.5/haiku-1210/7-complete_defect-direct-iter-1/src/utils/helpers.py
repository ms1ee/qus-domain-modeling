"""Small shared helper functions."""
import time


def format_timestamp(ts):
    """Format a Unix timestamp as a local time string."""
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(ts)))
