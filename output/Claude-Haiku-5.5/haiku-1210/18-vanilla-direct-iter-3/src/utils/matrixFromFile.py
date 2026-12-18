"""Read matrix data from space-separated TXT files."""

import os

import numpy as np


_VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage location: src/data/matrix.txt
DEFAULT_DATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
)
DEFAULT_DATA_PATH = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file is whitespace (space) separated. Lines beginning with '#'
    (after leading whitespace) are comments and blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.

    Returns a numpy float array. Raises ValueError with a clear message on
    invalid model, unreadable/malformed content, or shape constraints.
    """
    model_key = str(model).upper() if model is not None else ""
    if model_key not in _VALID_MODELS:
        raise ValueError(
            f"invalid model '{model}'; expected one of {', '.join(_VALID_MODELS)}"
        )

    if path is None:
        raise ValueError("no input file path given")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except FileNotFoundError:
        raise ValueError(f"file not found: '{path}'")
    except IsADirectoryError:
        raise ValueError(f"path is a directory, not a file: '{path}'")
    except PermissionError:
        raise ValueError(f"permission denied reading file: '{path}'")
    except UnicodeDecodeError:
        raise ValueError(f"file is not a valid UTF-8 text file: '{path}'")
    except OSError as exc:
        raise ValueError(f"cannot read file '{path}': {exc}")

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        row = []
        for tok in tokens:
            try:
                row.append(float(tok))
            except ValueError:
                raise ValueError(
                    f"non-numeric value '{tok}' on line {line_no} of '{path}'"
                )
        rows.append((line_no, row))

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    width = len(rows[0][1])
    for line_no, row in rows:
        if len(row) != width:
            raise ValueError(
                f"inconsistent number of columns on line {line_no} of '{path}' "
                f"(expected {width}, got {len(row)})"
            )

    A = np.array([row for _, row in rows], dtype=float)

    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )

    return A
