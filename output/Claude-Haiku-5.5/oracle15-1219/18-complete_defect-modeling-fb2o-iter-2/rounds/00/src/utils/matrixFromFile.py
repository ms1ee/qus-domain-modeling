"""Reading matrix data from TXT files."""

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


class MatrixFileError(Exception):
    """Raised when a matrix file cannot be read or contains invalid data."""


def _parse_line(line):
    content = line.split("#", 1)[0].strip()
    if not content:
        return None
    tokens = content.replace(",", " ").split()
    return [float(tok) for tok in tokens]


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (and blank lines) are ignored. Values may be
    separated by whitespace or commas.

    Args:
        path: path to the matrix file.
        model: one of "LU", "QR", "HR", "GR", "URV".

    Returns:
        numpy.ndarray of floats.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise MatrixFileError(
            f"Unsupported model '{model}'. Supported: {', '.join(SUPPORTED_MODELS)}"
        )

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise MatrixFileError(f"File not found: '{path}'")
    except IsADirectoryError:
        raise MatrixFileError(f"Path is a directory, not a file: '{path}'")
    except PermissionError:
        raise MatrixFileError(f"Permission denied reading file: '{path}'")
    except UnicodeDecodeError:
        raise MatrixFileError(f"File is not valid UTF-8 text: '{path}'")
    except OSError as exc:
        raise MatrixFileError(f"Cannot read file '{path}': {exc}")

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        try:
            row = _parse_line(line)
        except ValueError:
            raise MatrixFileError(
                f"Non-numeric value in '{path}' at line {lineno}: {line.strip()!r}"
            )
        if row is None:
            continue
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise MatrixFileError(
                f"Inconsistent row length in '{path}' at line {lineno}: "
                f"expected {width} values, found {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise MatrixFileError(f"No matrix data found in '{path}'")

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model_key == "LU" and m != n:
        raise MatrixFileError(
            f"LU decomposition requires a square matrix, got {m}x{n}"
        )
    if model_key == "QR" and m < n:
        raise MatrixFileError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {m}x{n}"
        )

    return A
