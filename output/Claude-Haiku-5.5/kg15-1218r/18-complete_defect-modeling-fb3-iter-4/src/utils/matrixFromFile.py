"""Reading matrix data from TXT files and managing default data paths."""
import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


def resolve_path(path):
    """Resolve a file path, falling back to the default data directory."""
    if os.path.isabs(path) or os.path.exists(path):
        return path
    candidate = os.path.join(DEFAULT_DATA_DIR, path)
    if os.path.exists(candidate):
        return candidate
    return path


def _parse_matrix_lines(lines):
    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"line {lineno}: non-numeric value in matrix data: {raw.strip()!r}")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"line {lineno}: expected {width} values per row but found {len(values)}"
            )
        rows.append(values)
    return rows


def load_array(path, model):
    """Load a matrix from a TXT file and validate it for the given model.

    model: "LU", "QR", "HR", "GR" or "URV".
    Lines starting with '#' are comments; blank lines are ignored.
    Raises FileNotFoundError / OSError for file problems and ValueError for
    invalid content or dimensions.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; choose from " + ", ".join(SUPPORTED_MODELS)
        )

    resolved = resolve_path(path)
    if not os.path.exists(resolved):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if os.path.isdir(resolved):
        raise IsADirectoryError(f"input path is a directory, not a file: '{path}'")

    with open(resolved, "r", encoding="utf-8") as handle:
        lines = handle.readlines()

    rows = _parse_matrix_lines(lines)
    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array(rows, dtype=float)
    if A.shape[1] == 0:
        raise ValueError(f"no matrix data found in '{path}'")
    if not np.all(np.isfinite(A)):
        raise ValueError(f"matrix data in '{path}' contains non-finite values")

    rows_n, cols_n = A.shape
    if model_key == "LU" and rows_n != cols_n:
        raise ValueError(f"LU requires a square matrix, got {rows_n} x {cols_n}")
    if model_key == "QR" and rows_n < cols_n:
        raise ValueError(f"QR (Gram-Schmidt) requires rows >= cols, got {rows_n} x {cols_n}")

    return A
