"""Loading matrices from TXT data files."""

import os
import re

import numpy as np

from config import SUPPORTED_MODELS

# Values may be separated by whitespace, commas or semicolons.
_DELIMITER_PATTERN = re.compile(r"[\s,;]+")


class MatrixFileError(ValueError):
    """Raised when a matrix data file cannot be read or is invalid."""


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (and text after '#') are treated as comments;
    blank lines are ignored. Values may be separated by whitespace, commas
    or semicolons.

    Args:
        path: path to the matrix data file.
        model: "LU", "QR", "HR", "GR" or "URV".

    Returns:
        numpy.ndarray of dtype float with shape (rows, columns).
    """
    key = str(model).upper() if model is not None else ""
    if key not in SUPPORTED_MODELS:
        raise MatrixFileError(
            f"Unsupported model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}."
        )

    if not isinstance(path, str) or not path.strip():
        raise MatrixFileError("No input file path was given.")
    if not os.path.exists(path):
        raise MatrixFileError(f"Input file not found: {path}")
    if os.path.isdir(path):
        raise MatrixFileError(f"Input path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except UnicodeDecodeError:
        raise MatrixFileError(f"Input file is not a valid UTF-8 text file: {path}")
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise MatrixFileError(f"Cannot read input file {path}: {reason}")

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise MatrixFileError(
                f"{path}, line {lineno}: non-numeric value in '{content}'."
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise MatrixFileError(
                f"{path}, line {lineno}: expected {width} values per row, "
                f"found {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise MatrixFileError(f"No matrix data found in file: {path}")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise MatrixFileError(f"{path}: matrix contains non-finite values.")

    if key == "QR" and A.shape[0] < A.shape[1]:
        raise MatrixFileError(
            f"QR (Gram-Schmidt) requires rows >= columns, but the matrix is "
            f"{A.shape[0]} x {A.shape[1]}."
        )

    return A
