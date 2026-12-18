"""General helpers: logging setup, directory creation, backups and safe text writing."""

import datetime
import logging
import os
import shutil

logger = logging.getLogger(__name__)


def setup_logging(level="INFO"):
    """Configure the root logger once with a readable format."""
    numeric_level = getattr(logging, str(level).upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def ensure_dirs(paths):
    """Create every directory in ``paths`` if it does not exist yet."""
    for path in paths:
        os.makedirs(path, exist_ok=True)


def backup_file(path, backup_dir):
    """Copy an existing file into ``backup_dir`` with a timestamp suffix.

    Returns the backup path, or None when the source file does not exist.
    """
    if not os.path.isfile(path):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    name, ext = os.path.splitext(os.path.basename(path))
    destination = os.path.join(backup_dir, f"{name}_{stamp}{ext}")
    shutil.copy2(path, destination)
    logger.info("Backed up %s to %s", path, destination)
    return destination


def write_text(path, text, backup_dir=None):
    """Write text (UTF-8) to ``path``, backing up any previous version first."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    if backup_dir:
        backup_file(path, backup_dir)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    logger.info("Wrote %s", path)
    return path
