"""Reading and storing matrix data files.

Input files are text files with space-separated values (comma-separated
values are also accepted). Lines starting with '#' and blank lines are ignored.
Saved matrices are stored as comma-separated values in the default data directory.
"""
import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# DataStoragePath: default directory for stored matrix data files.
DEFAULT_DATA_DIRECTORY = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)


def default_storage_path(filename):
    """Return the path of a file inside the default data directory."""
    return os.path.join(DEFAULT_DATA_DIRECTORY, filename)


def load_array(path, model):
    """Load a matrix from a text file as a numpy float array.

    model: one of "LU", "QR", "HR", "GR", "URV".
    Raises ValueError for an unsupported model or malformed data,
    and OSError subclasses for file access problems.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as handle:
        for line_number, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric entry on line {line_number}: '{line}'"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"inconsistent row length on line {line_number}: "
                    f"expected {width} values, found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")
    return np.array(rows, dtype=float)


def save_array(A, path):
    """Save a matrix as comma-separated values to the given path."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for row in A:
            handle.write(",".join(repr(float(v)) for v in row) + "\n")
