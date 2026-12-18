"""Loading matrices from text files and default data storage management."""

import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <project root>/data (project root = parent of src/)
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_PATH = os.path.join(os.path.dirname(_SRC_DIR), "data")

_DELIMITER_PATTERN = re.compile(r"[,;\t ]+")


def default_data_path():
    """Return the default directory used to look up matrix data files."""
    return DEFAULT_DATA_PATH


def resolve_path(path):
    """Resolve a file path: use it as given if it exists, otherwise try the default data directory."""
    if os.path.isfile(path):
        return path
    candidate = os.path.join(DEFAULT_DATA_PATH, path)
    if os.path.isfile(candidate):
        return candidate
    return path


def load_array(path, model):
    """Load a matrix from a text file and return it as a numpy float array.

    Values may be separated by commas, semicolons, tabs or spaces.
    Lines starting with '#' and blank lines are ignored.
    model must be one of "LU", "QR", "HR", "GR" or "URV".
    Raises ValueError for invalid content or unsupported model, and
    OSError subclasses (with clear messages) for file problems.
    """
    if model not in VALID_MODELS:
        raise ValueError(f"unsupported model '{model}'; expected one of {', '.join(VALID_MODELS)}")

    resolved = resolve_path(path)
    try:
        with open(resolved, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(
            f"matrix file not found: '{path}' (also searched '{DEFAULT_DATA_PATH}')"
        ) from None
    except IsADirectoryError:
        raise IsADirectoryError(f"'{path}' is a directory, not a matrix file") from None
    except PermissionError:
        raise PermissionError(f"permission denied when reading '{path}'") from None
    except UnicodeDecodeError:
        raise ValueError(f"'{path}' is not a valid UTF-8 text file") from None

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
        tokens = [t for t in _DELIMITER_PATTERN.split(line) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"line {lineno} of '{path}' contains a non-numeric value") from None
        rows.append(row)

    if not rows:
        raise ValueError(f"'{path}' contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"matrix row {idx} has {len(row)} values, expected {width}; rows must be rectangular"
            )

    A = np.array(rows, dtype=float)
    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError("QR (Gram-Schmidt) requires a matrix with rows >= columns")
    return A
