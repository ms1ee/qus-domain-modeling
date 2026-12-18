"""Read matrix data from TXT files and manage the default data path."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.normpath(os.path.join(_SRC_DIR, "..", "data"))
DEFAULT_INPUT_NAME = "matrix.txt"

_SEPARATOR = re.compile(r"[\s,]+")


def get_default_data_dir():
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIR


def resolve_path(path):
    """Resolve an input path.

    An existing path is used as given. Otherwise the path is interpreted
    relative to the default data directory.
    """
    if os.path.isfile(path):
        return path
    candidate = os.path.join(get_default_data_dir(), path)
    if os.path.isfile(candidate):
        return candidate
    return path


def _parse_matrix_lines(lines, path):
    rows = []
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _SEPARATOR.split(content) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"{path}: line {line_no} contains a non-numeric value: {raw.strip()!r}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")
    width = len(rows[0])
    for idx, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"{path}: row {idx + 1} has {len(row)} values, expected {width}"
            )
    return rows


def load_array(path, model):
    """Load a matrix from a TXT file and validate it for the given model.

    model: "LU", "QR", "HR", "GR" or "URV".
    Lines starting with '#' (and inline text after '#') are comments; blank
    lines are ignored. Values may be separated by whitespace or commas.
    Returns a numpy float array.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model {model!r}; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    model = model.upper()

    if path is None:
        path = DEFAULT_INPUT_NAME
    resolved = resolve_path(path)
    if not os.path.exists(resolved):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(resolved):
        raise ValueError(f"input path is a directory, not a file: {path}")

    try:
        with open(resolved, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied reading input file: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"input file is not valid UTF-8 text: {path}")
    except OSError as exc:
        raise OSError(f"cannot read input file {path}: {exc.strerror or exc}")

    rows = _parse_matrix_lines(lines, path)
    A = np.array(rows, dtype=float)

    if model == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )
    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]}x{A.shape[1]}"
        )
    return A
