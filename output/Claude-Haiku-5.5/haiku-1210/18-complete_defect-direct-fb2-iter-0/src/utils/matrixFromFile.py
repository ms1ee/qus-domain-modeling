"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain comment lines starting with '#' (inline '#' comments
    are also ignored) and blank lines. Values may be separated by whitespace
    or commas. For model "LU" the matrix must be square.

    Returns a numpy float array. Raises ValueError with a clear message on
    any problem with the model name or the file contents.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError("unsupported model '%s'; choose from %s"
                         % (model, ", ".join(SUPPORTED_MODELS)))

    if path is None or str(path).strip() == "":
        raise ValueError("no data file path given")
    if not os.path.exists(path):
        raise ValueError("data file not found: '%s'" % path)
    if os.path.isdir(path):
        raise ValueError("expected a file but got a directory: '%s'" % path)

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except UnicodeDecodeError:
        raise ValueError("data file '%s' is not a valid UTF-8 text file" % path)
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise ValueError("cannot read data file '%s': %s" % (path, reason))

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError("invalid numeric value on line %d of '%s'" % (lineno, path))
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError("inconsistent row length on line %d of '%s': expected %d values, got %d"
                             % (lineno, path, width, len(row)))
        rows.append(row)

    if not rows:
        raise ValueError("data file '%s' contains no matrix data" % path)

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError("data file '%s' contains non-finite values" % path)
    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix, but '%s' has shape %dx%d"
                         % (path, A.shape[0], A.shape[1]))
    return A
