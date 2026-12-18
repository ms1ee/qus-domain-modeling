import os
import re

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: src/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_INPUT_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

_DELIMITER = re.compile(r"[,\s;]+")


def _resolve_path(path):
    """Return an existing file path, trying the default data directory as fallback."""
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_DATA_DIR, path)
        if os.path.isfile(candidate):
            return candidate
    return path


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines beginning
    with '#' (and anything after an inline '#') are comments; blank lines are ignored.
    `model` is one of "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.
    Returns a 2-D numpy float array.
    """
    model_name = str(model).strip().upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            "unknown model '%s'; valid models: %s" % (model, ", ".join(VALID_MODELS))
        )

    if path is None or str(path).strip() == "":
        raise ValueError("no input file path given")

    resolved = _resolve_path(str(path))
    if os.path.isdir(resolved):
        raise OSError("'%s' is a directory, not a file" % resolved)
    if not os.path.isfile(resolved):
        raise FileNotFoundError("'%s' does not exist" % resolved)

    try:
        with open(resolved, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError("file '%s' is not a valid text file (%s)" % (resolved, exc))

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = [t for t in _DELIMITER.split(line) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError("non-numeric value on line %d: %r" % (lineno, raw.rstrip()))
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                "inconsistent row length on line %d: expected %d values, got %d"
                % (lineno, width, len(values))
            )
        rows.append(values)

    if not rows:
        raise ValueError("file '%s' contains no matrix data" % resolved)

    A = np.array(rows, dtype=float)
    if A.ndim != 2 or A.shape[1] == 0:
        raise ValueError("file '%s' does not contain a valid matrix" % resolved)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            "LU decomposition requires a square matrix, got %d x %d"
            % (A.shape[0], A.shape[1])
        )

    return A
