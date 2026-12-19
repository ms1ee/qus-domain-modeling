"""General helpers: directories, logging, file backups and text output."""

import logging
import os
import shutil
from datetime import datetime


def ensure_dir(path):
    """Create ``path`` (including parents) if it does not exist and return it."""
    os.makedirs(path, exist_ok=True)
    return path


def setup_logging(log_file=None, level=logging.INFO):
    """Configure root logging to the console and, optionally, a log file."""
    handlers = [logging.StreamHandler()]
    if log_file:
        ensure_dir(os.path.dirname(os.path.abspath(log_file)))
        handlers.append(logging.FileHandler(log_file, mode="w", encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def backup_file(path, backup_dir):
    """Copy ``path`` into ``backup_dir`` with a timestamp suffix.

    Returns the backup path, or None if the source file does not exist.
    """
    if not os.path.isfile(path):
        return None
    ensure_dir(backup_dir)
    stem, ext = os.path.splitext(os.path.basename(path))
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destination = os.path.join(backup_dir, f"{stem}_{stamp}{ext}")
    shutil.copy2(path, destination)
    return destination


def write_text(path, text):
    """Write UTF-8 text to ``path``, creating parent directories first."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path
