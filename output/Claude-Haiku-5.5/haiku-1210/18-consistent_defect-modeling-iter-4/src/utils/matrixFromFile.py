"""Reading matrix data from TXT files and default data storage management."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage configuration
DEFAULT_DATA_PATH = "data"
STORAGE_FORMAT = "comma-separated values"


def _check_model(model):
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            "Unsupported model '%s'. Supported models: %s"
            % (model, ", ".join(SUPPORTED_MODELS))
        )
    return model.upper()


def resolve_path(path):
    """Resolve a matrix file path.

    If the given path does not exist as-is and is relative, it is looked up
    inside the default data storage directory.
    """
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_DATA_PATH, path)
        if os.path.isfile(candidate):
            return candidate
    return path


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values are normally separated by spaces; commas are also accepted.
    Lines starting with '#' (after optional whitespace) are comments, and
    blank lines are ignored. Text after '#' on a data line is ignored.

    model: "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float array.
    Raises FileNotFoundError, OSError, or ValueError with a clear message.
    """
    _check_model(model)
    resolved = resolve_path(path)

    if not os.path.exists(resolved):
        raise FileNotFoundError("Matrix file not found: '%s'" % path)
    if os.path.isdir(resolved):
        raise IsADirectoryError("Expected a file but got a directory: '%s'" % path)

    try:
        with open(resolved, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError("Permission denied when reading: '%s'" % path)
    except UnicodeDecodeError:
        raise ValueError("Matrix file is not a valid text file: '%s'" % path)
    except OSError as exc:
        raise OSError("Cannot read matrix file '%s': %s" % (path, exc))

    rows = []
    expected_cols = None
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        data = stripped.split("#", 1)[0]
        data = data.replace(",", " ")
        tokens = data.split()
        if not tokens:
            continue
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                "Invalid numeric value on line %d of '%s': %s"
                % (line_no, path, stripped)
            )
        if expected_cols is None:
            expected_cols = len(row)
        elif len(row) != expected_cols:
            raise ValueError(
                "Inconsistent number of columns on line %d of '%s': expected %d, got %d"
                % (line_no, path, expected_cols, len(row))
            )
        rows.append(row)

    if not rows:
        raise ValueError("Matrix file contains no matrix data: '%s'" % path)

    return np.array(rows, dtype=float)
