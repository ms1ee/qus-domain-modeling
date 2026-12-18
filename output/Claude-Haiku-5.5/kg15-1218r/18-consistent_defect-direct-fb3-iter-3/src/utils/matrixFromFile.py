"""Load matrices from text files and manage default data paths."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


def default_data_dir():
    """Return the default directory where matrix data files are stored."""
    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(src_dir, "data")


def default_path(model):
    """Return the default comma-separated data file path for a model."""
    return os.path.join(default_data_dir(), f"{model}.csv")


def load_array(path, model):
    """Load a matrix from a data file.

    Parameters
    ----------
    path : str or None
        Path to the matrix file. Values may be separated by spaces, tabs or
        commas. Lines starting with '#' and blank lines are ignored. If None,
        the default data file for ``model`` is used.
    model : str
        One of "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray
        Matrix of floats.
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    if path is None:
        path = default_path(model_name)

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except FileNotFoundError:
        raise OSError(f"matrix file not found: '{path}'") from None
    except IsADirectoryError:
        raise OSError(f"matrix path is a directory, not a file: '{path}'") from None
    except PermissionError:
        raise OSError(f"permission denied reading matrix file: '{path}'") from None
    except UnicodeDecodeError:
        raise ValueError(f"matrix file is not a valid text file: '{path}'") from None
    except OSError as exc:
        raise OSError(f"cannot read matrix file '{path}': {exc.strerror or exc}") from None

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"non-numeric value on line {line_no} of '{path}': {stripped!r}"
            ) from None
        rows.append(row)

    if not rows:
        raise ValueError(f"matrix file contains no data: '{path}'")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length in '{path}': data row {idx} has "
                f"{len(row)} values, expected {width}"
            )

    return np.array(rows, dtype=float)
