"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_MATRIX_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_MATRIX_FILE


def get_default_data_dir():
    """Return the default data storage directory."""
    return DEFAULT_DATA_DIR


def load_array(path, model):
    """
    Load a matrix from a TXT file.

    The file may contain blank lines and comment lines starting with '#'
    (an inline '#' starts a comment as well). Values may be separated by
    whitespace or commas.

    model must be one of "LU", "QR", "HR", "GR" or "URV". For "QR" the
    matrix must have at least as many rows as columns.

    Returns a numpy float array.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}."
        )
    model = model.upper()

    if path is None or str(path).strip() == "":
        raise ValueError("No matrix data file path was given.")
    path = str(path)

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"Matrix data file not found: {path}")
    except IsADirectoryError:
        raise IsADirectoryError(f"Matrix data path is a directory, not a file: {path}")
    except PermissionError:
        raise PermissionError(f"Permission denied when reading matrix data file: {path}")
    except UnicodeDecodeError as e:
        raise ValueError(f"Matrix data file is not valid UTF-8 text: {path} ({e})")
    except OSError as e:
        raise OSError(f"Could not read matrix data file {path}: {e}")

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in re.split(r"[\s,]+", content) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"Invalid numeric value on line {line_no} of {path}: '{raw.rstrip()}'"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"Matrix data file contains no matrix values: {path}")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"Inconsistent row length in {path}: row 1 has {width} values, "
                f"but row {idx} has {len(row)} values."
            )

    A = np.array(rows, dtype=float)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires a matrix with rows >= columns, "
            f"but the matrix in {path} has shape {A.shape[0]}x{A.shape[1]}."
        )

    return A
