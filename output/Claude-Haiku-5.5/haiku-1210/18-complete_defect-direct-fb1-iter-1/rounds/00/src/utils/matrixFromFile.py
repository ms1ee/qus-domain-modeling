"""Load matrix data from TXT files and manage default data paths."""

import os

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <src>/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)


class MatrixFileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""


def default_path(model):
    """Return the default data file path for the given algorithm."""
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' are comments (inline '#' comments are also
    stripped), blank lines are ignored, and values may be separated by
    whitespace or commas. Returns a 2-D numpy float array.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    model = model.upper()

    if not path:
        raise MatrixFileError("no input file path was given")
    if not os.path.exists(path):
        raise MatrixFileError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise MatrixFileError(f"input path is a directory, not a file: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise MatrixFileError(f"permission denied reading file: '{path}'")
    except UnicodeDecodeError:
        raise MatrixFileError(f"file is not valid UTF-8 text: '{path}'")
    except OSError as exc:
        raise MatrixFileError(f"cannot read file '{path}': {exc}")

    rows = []
    expected_cols = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise MatrixFileError(
                f"non-numeric value on line {lineno} of '{path}': {content!r}"
            )
        if expected_cols is None:
            expected_cols = len(values)
        elif len(values) != expected_cols:
            raise MatrixFileError(
                f"inconsistent row length on line {lineno} of '{path}': "
                f"expected {expected_cols} values, found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise MatrixFileError(f"no matrix data found in '{path}'")

    import numpy as np

    A = np.array(rows, dtype=float)
    if A.ndim != 2 or A.size == 0:
        raise MatrixFileError(f"invalid matrix data in '{path}'")
    if not np.all(np.isfinite(A)):
        raise MatrixFileError(f"matrix contains non-finite values: '{path}'")
    return A
