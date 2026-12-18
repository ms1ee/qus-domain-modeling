"""General helpers: logging, directory management and file writers."""

import csv
import json
import logging
import math
from pathlib import Path
from typing import Any, Iterable, Sequence

from config import (DATA_DIR, FRAMES_DIR, IMAGES_DIR, OUTPUT_DATA_DIR,
                    OUTPUT_DIR, REPORTS_DIR, RESULTS_DIR)

LOGGER = logging.getLogger("epidemic")


def setup_logging(level: int = logging.INFO, log_file: Path = None) -> logging.Logger:
    """Configure the project logger once (console and optional file output)."""
    if LOGGER.handlers:
        return LOGGER
    LOGGER.setLevel(level)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    LOGGER.addHandler(console)
    if log_file is not None:
        try:
            ensure_dir(Path(log_file).parent)
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setFormatter(formatter)
            LOGGER.addHandler(file_handler)
        except OSError as exc:
            LOGGER.warning("Could not create log file %s: %s", log_file, exc)
    return LOGGER


def ensure_dir(path) -> Path:
    """Create a directory (and parents) if it does not exist."""
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def ensure_output_directories() -> None:
    """Create every data, image, result and report directory of the project."""
    for directory in (DATA_DIR, OUTPUT_DIR, OUTPUT_DATA_DIR, IMAGES_DIR,
                      FRAMES_DIR, RESULTS_DIR, REPORTS_DIR):
        ensure_dir(directory)


def write_text(path, text: str) -> Path:
    """Write text (UTF-8) to path, creating parent directories."""
    target = Path(path)
    ensure_dir(target.parent)
    target.write_text(text, encoding="utf-8")
    LOGGER.info("Wrote %s", target)
    return target


def write_csv(path, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> Path:
    """Write a CSV file with a header row."""
    target = Path(path)
    ensure_dir(target.parent)
    with open(target, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(list(header))
        writer.writerows(rows)
    LOGGER.info("Wrote %s", target)
    return target


def write_json(path, obj: Any) -> Path:
    """Write an object as indented JSON."""
    target = Path(path)
    ensure_dir(target.parent)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)
    LOGGER.info("Wrote %s", target)
    return target


def format_float(value, digits: int = 6) -> str:
    """Format a float, returning 'nan' for None or non-finite values."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "nan"
    if not math.isfinite(number):
        return "nan"
    return f"{number:.{digits}g}"
