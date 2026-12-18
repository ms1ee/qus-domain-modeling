"""Load matrices from text files.

TXT files use whitespace-separated values; CSV files (.csv extension) use commas.
Lines starting with '#' and blank lines are ignored.
"""

import math
import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


class MatrixFileError(Exception):
    """Raised for file-related problems with a clear, user-facing message."""


def load_array(path, model):
    """Load a matrix from `path` for the given model name and return a float numpy array.

    model: "LU", "QR", "HR", "GR" or "URV".
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            "unsupported algorithm '{}'; choose one of: {}".format(
                model, ", ".join(SUPPORTED_MODELS)
            )
        )

    if path is None or not str(path).strip():
        raise MatrixFileError("no input file path was given")
    if not os.path.exists(path):
        raise MatrixFileError("file not found: '{}'".format(path))
    if os.path.isdir(path):
        raise MatrixFileError("'{}' is a directory, not a file".format(path))

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except PermissionError:
        raise MatrixFileError("permission denied reading '{}'".format(path))
    except UnicodeDecodeError:
        raise MatrixFileError("'{}' is not a valid UTF-8 text file".format(path))
    except OSError as exc:
        raise MatrixFileError("cannot read '{}': {}".format(path, exc.strerror or exc))

    is_csv = str(path).lower().endswith(".csv")

    rows = []
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if is_csv:
            tokens = [tok.strip() for tok in stripped.split(",")]
        else:
            tokens = stripped.split()

        row = []
        for tok in tokens:
            try:
                value = float(tok)
            except ValueError:
                raise MatrixFileError(
                    "{}:{}: non-numeric value '{}'".format(path, lineno, tok)
                )
            if not math.isfinite(value):
                raise MatrixFileError(
                    "{}:{}: non-finite value '{}'".format(path, lineno, tok)
                )
            row.append(value)

        if rows and len(row) != len(rows[0]):
            raise MatrixFileError(
                "{}:{}: row has {} values, expected {}".format(
                    path, lineno, len(row), len(rows[0])
                )
            )
        rows.append(row)

    if not rows or len(rows[0]) == 0:
        raise MatrixFileError("'{}' contains no matrix data".format(path))

    A = np.array(rows, dtype=float)

    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise MatrixFileError(
            "QR (Gram-Schmidt) requires a matrix with rows >= columns; got {}x{}".format(
                A.shape[0], A.shape[1]
            )
        )

    return A
