"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data directory: <project root>/data, where the project root is the
# parent of the src/ directory.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_DIR = os.path.normpath(
    os.path.join(_THIS_DIR, os.pardir, os.pardir, "data"))


def default_path(model):
    """Return the default data file path for the given model."""
    model = _validate_model(model)
    return os.path.join(DEFAULT_DATA_DIR, "%s.txt" % model)


def _validate_model(model):
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise ValueError(
            "unknown model %r; valid models are: %s"
            % (model, ", ".join(VALID_MODELS)))
    return model.upper()


def load_array(path, model):
    """Load a matrix from a TXT file.

    Args:
        path: path to the data file. If None, the default path for the
            model is used.
        model: one of "LU", "QR", "HR", "GR" or "URV".

    Returns:
        numpy.ndarray of floats.

    File format: rows of whitespace- or comma-separated numbers. Lines whose
    first non-blank character is '#' are comments; blank lines are ignored.

    Raises:
        ValueError: for unknown models, malformed or empty data.
        OSError: for file access problems (missing file, directory, etc.).
    """
    model = _validate_model(model)
    if path is None:
        path = default_path(model)

    if os.path.isdir(path):
        raise IsADirectoryError(
            "input path is a directory, not a file: %s" % path)
    if not os.path.exists(path):
        raise FileNotFoundError("input file not found: %s" % path)

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise PermissionError("permission denied reading file: %s" % path)
    except UnicodeDecodeError:
        raise ValueError("file is not a valid text file: %s" % path)

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.replace(",", " ").split()
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                "%s line %d: non-numeric value in matrix data: %r"
                % (path, lineno, line))
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                "%s line %d: expected %d values per row, found %d"
                % (path, lineno, width, len(values)))
        rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file: %s" % path)

    return np.array(rows, dtype=float)
