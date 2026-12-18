"""Reading matrix data from TXT files and default data storage management."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <src>/data
DEFAULT_DATA_DIRECTORY = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def resolve_path(path):
    """Resolve a data file path.

    The path is used as given if it exists. Otherwise, a relative path is
    looked up inside the default data directory. If nothing exists, the
    original path is returned so that the caller reports it.
    """
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_DATA_DIRECTORY, path)
        if os.path.isfile(candidate):
            return candidate
    return path


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons, tabs or spaces.
    Lines starting with '#' are comments (text after '#' is ignored),
    and blank lines are skipped.

    model: "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float ndarray of shape (rows, columns).
    Raises ValueError for an unsupported model or malformed data,
    FileNotFoundError if the file does not exist, and OSError if the
    file cannot be read.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Choose one of: "
            + ", ".join(SUPPORTED_MODELS)
        )

    resolved = resolve_path(path)
    if not os.path.isfile(resolved):
        raise FileNotFoundError(f"Matrix data file not found: '{path}'")

    try:
        with open(resolved, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"Matrix data file is not a valid text file: {exc}")
    except OSError as exc:
        raise OSError(f"Cannot read matrix data file '{path}': {exc.strerror}")

    rows = []
    for lineno, line in enumerate(lines, start=1):
        content = line.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"Invalid numeric value on line {lineno} of '{path}'."
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"Matrix data file '{path}' contains no numeric data.")

    width = len(rows[0])
    for lineno, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"Inconsistent row length in '{path}': expected {width} "
                f"values per row, but found {len(row)} in data row {lineno}."
            )

    return np.array(rows, dtype=float)
