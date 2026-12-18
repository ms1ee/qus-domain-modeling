"""General helpers: logging configuration, directory creation and text output."""

import logging
import os


def get_logger(name):
    """Return a module-level logger."""
    return logging.getLogger(name)


def configure_logging(level=logging.INFO, log_file=None):
    """Configure root logging to the console and, optionally, a log file."""
    handlers = [logging.StreamHandler()]
    if log_file:
        os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def ensure_dirs(*paths):
    """Create every directory in ``paths`` if it does not exist."""
    for path in paths:
        os.makedirs(path, exist_ok=True)


def write_lines(path, lines):
    """Write ``lines`` (one string per line) to a UTF-8 text file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for line in lines:
            handle.write(f"{line}\n")
    return path


def format_table(headers, rows):
    """Return a plain-text table with aligned columns."""
    table = [list(map(str, headers))] + [list(map(str, row)) for row in rows]
    widths = [max(len(row[i]) for row in table) for i in range(len(headers))]
    lines = []
    for index, row in enumerate(table):
        lines.append("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
        if index == 0:
            lines.append("  ".join("-" * w for w in widths))
    return lines
