"""File-system and serialization helpers shared by the output modules."""

import csv
import json
import logging
import os

logger = logging.getLogger(__name__)


def ensure_directories(paths):
    """Create every directory in ``paths``; existing ones are kept."""
    for path in paths:
        os.makedirs(path, exist_ok=True)


def _ensure_parent(path):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def write_text(path, lines):
    """Write an iterable of lines to ``path`` as UTF-8 text."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines))
        handle.write("\n")
    logger.info("Wrote %s", path)
    return path


def write_csv(path, header, rows):
    """Write a CSV file with a header row followed by ``rows``."""
    _ensure_parent(path)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    logger.info("Wrote %s", path)
    return path


def write_array_lines(path, values, fmt="%.4f", header=None):
    """Write one formatted value per line; header lines are prefixed by '#'."""
    if header is None:
        header_lines = []
    elif isinstance(header, str):
        header_lines = [header]
    else:
        header_lines = list(header)
    lines = [f"# {line}" for line in header_lines]
    lines.extend(fmt % float(value) for value in values)
    return write_text(path, lines)


def save_json(path, data):
    """Serialize ``data`` as indented JSON."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    logger.info("Wrote %s", path)
    return path
