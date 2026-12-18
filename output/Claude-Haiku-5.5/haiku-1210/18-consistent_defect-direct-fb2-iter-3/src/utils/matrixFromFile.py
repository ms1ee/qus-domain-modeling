"""Reading matrix data from text files and managing default data paths.

Data files may contain '#' comment lines and blank lines. Values may be
separated by whitespace (TXT style) or commas (CSV style); each non-blank
data line is one matrix row.
"""

import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data directory: <project root>/data (project root is the parent of src/)
DEFAULT_DATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)


def _normalize_model(model):
    if not isinstance(model, str):
        raise ValueError(
            f"model must be one of {', '.join(SUPPORTED_MODELS)}, got {model!r}")
    key = model.strip().upper()
    if key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; choose one of {', '.join(SUPPORTED_MODELS)}")
    return key


def default_data_path(model):
    """Return the default data file path for a model (comma-separated values)."""
    key = _normalize_model(model)
    return os.path.join(DEFAULT_DATA_DIR, f"{key}.csv")


def _split_line(line):
    if "," in line:
        return [tok.strip() for tok in line.split(",")]
    return line.split()


def load_array(path, model):
    """Load a matrix from a file.

    Args:
        path: file path; if None, the default data file for the model is used.
        model: "LU", "QR", "HR", "GR" or "URV".

    Returns:
        numpy float ndarray of shape (rows, cols).

    Raises:
        ValueError: invalid model, malformed or empty data.
        OSError subclasses (FileNotFoundError, PermissionError, ...): file issues.
    """
    key = _normalize_model(model)
    if path is None:
        path = default_data_path(key)

    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory")

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: '{path}'")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = _split_line(line)
            values = []
            for tok in tokens:
                if tok == "":
                    raise ValueError(f"line {lineno}: empty value in row")
                try:
                    values.append(float(tok))
                except ValueError:
                    raise ValueError(
                        f"line {lineno}: non-numeric value '{tok}'") from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values but found {len(values)}")
            rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    return np.array(rows, dtype=float)
