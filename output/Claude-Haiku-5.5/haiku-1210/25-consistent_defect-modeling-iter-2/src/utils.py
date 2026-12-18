"""General file-system and serialisation helpers used across the project."""

import json
import logging
import os

import pandas as pd

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setup_logging(level=logging.INFO):
    """Configure a simple console logger for the whole program."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def ensure_directories(paths):
    """Create every directory in ``paths`` if it does not exist."""
    for path in paths:
        os.makedirs(path, exist_ok=True)


def write_lines(path, lines):
    """Write a list of text lines to ``path`` (UTF-8) and return the path."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote %s", path)
    return path


def write_csv(path, frame):
    """Write a pandas DataFrame as CSV without the index."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    frame.to_csv(path, index=False)
    logger.info("Wrote %s", path)
    return path


def write_json(path, obj):
    """Serialise ``obj`` as indented JSON."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)
    logger.info("Wrote %s", path)
    return path


def read_json(path):
    """Load and return a JSON document."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
