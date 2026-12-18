"""Reading matrix data from TXT files and managing the default data location."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Project root is two levels above src/utils/.
_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = "matrix.txt"

_SEPARATOR_RE = re.compile(r"[,\s;]+")


def get_default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE)


def _resolve_path(path):
    """Resolve the data file path, falling back to the default data directory."""
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_DATA_DIR, path)
        if os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError(
        f"'{path}' (also searched in default data directory '{DEFAULT_DATA_DIR}')"
    )


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines and blank lines. Values in a row
    may be separated by whitespace, commas or semicolons.

    Args:
        path: path to the matrix data file.
        model: algorithm code, one of "LU", "QR", "HR", "GR", "URV".

    Returns:
        numpy.ndarray of dtype float with shape (rows, columns).

    Raises:
        ValueError: unsupported model, malformed or empty data.
        FileNotFoundError: the file does not exist.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported algorithm '{model}'; choose one of: {', '.join(SUPPORTED_MODELS)}"
        )

    resolved = _resolve_path(path)

    rows = []
    with open(resolved, "r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            tokens = [t for t in _SEPARATOR_RE.split(stripped) if t]
            try:
                row = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"{resolved}: line {lineno}: non-numeric value in '{stripped}'"
                ) from None
            if not all(np.isfinite(row)):
                raise ValueError(
                    f"{resolved}: line {lineno}: non-finite value in '{stripped}'"
                )
            if rows and len(row) != len(rows[0]):
                raise ValueError(
                    f"{resolved}: line {lineno}: expected {len(rows[0])} columns, "
                    f"found {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError(f"{resolved}: no matrix data found")

    return np.array(rows, dtype=float)
