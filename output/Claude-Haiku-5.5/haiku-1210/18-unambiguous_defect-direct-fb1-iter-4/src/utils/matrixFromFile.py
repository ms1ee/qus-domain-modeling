"""Load matrices from TXT files and manage the default data path."""
import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = "matrix.txt"

_DELIMITER_RE = re.compile(r"[,;\s]+")


def default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons, or whitespace. Lines starting
    with '#' (and anything after '#') are comments; blank lines are ignored.

    Args:
        path: path to the TXT file.
        model: one of "LU", "QR", "HR", "GR", "URV".

    Returns:
        numpy float ndarray of shape (rows, cols).

    Raises:
        ValueError: invalid model, malformed data, or empty matrix.
        OSError: file missing or unreadable (with a clear message).
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if not path:
        raise ValueError("no input file path given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix file not found: '{path}'")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but got a directory: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied reading '{path}'")
    except UnicodeDecodeError:
        raise ValueError(f"file '{path}' is not a valid UTF-8 text file")
    except OSError as exc:
        raise OSError(f"cannot read '{path}': {exc.strerror or exc}")

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        content = line.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_RE.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"{path}: line {lineno} contains non-numeric data: '{content}'")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{path}: line {lineno} has {len(values)} values, expected {width}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    return np.array(rows, dtype=float)
