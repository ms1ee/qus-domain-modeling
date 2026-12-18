"""Load matrices from whitespace-separated TXT files."""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
# Algorithms based on orthogonalization of columns require rows >= columns.
TALL_REQUIRED_MODELS = ("QR", "HR", "GR")


class MatrixFileError(Exception):
    """Raised when a matrix file cannot be read or contains invalid data."""


def _normalize_model(model):
    if not isinstance(model, str):
        raise ValueError(f"unsupported model: {model!r}")
    key = model.strip().upper()
    if key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    return key


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file is whitespace-separated. Lines starting with '#' (after optional
    leading whitespace) and blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV". Used to validate the matrix shape
    required by the chosen algorithm.

    Returns a numpy float array.
    """
    model_key = _normalize_model(model)

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise MatrixFileError(f"file not found: '{path}'")
    except IsADirectoryError:
        raise MatrixFileError(f"path is a directory, not a file: '{path}'")
    except PermissionError:
        raise MatrixFileError(f"permission denied when reading: '{path}'")
    except UnicodeDecodeError:
        raise MatrixFileError(f"file is not a valid UTF-8 text file: '{path}'")
    except OSError as exc:
        raise MatrixFileError(f"cannot read file '{path}': {exc.strerror or exc}")

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise MatrixFileError(
                f"'{path}': line {lineno} contains a non-numeric value: '{line}'"
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise MatrixFileError(
                f"'{path}': line {lineno} has {len(values)} values, expected {width}"
            )
        rows.append(values)

    if not rows:
        raise MatrixFileError(f"'{path}' contains no matrix data")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise MatrixFileError(f"'{path}' contains non-finite values (NaN or infinity)")

    if model_key in TALL_REQUIRED_MODELS and A.shape[0] < A.shape[1]:
        raise MatrixFileError(
            f"model {model_key} requires a matrix with rows >= columns, "
            f"got {A.shape[0]}x{A.shape[1]}"
        )
    return A
