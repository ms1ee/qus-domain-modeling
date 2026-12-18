"""Reading matrix data from TXT files and default data path management."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIRECTORY = os.path.join(os.path.dirname(_SRC_DIR), "data")


def get_default_data_directory():
    """Return the default directory used to store matrix data files."""
    return DEFAULT_DATA_DIRECTORY


def resolve_path(path):
    """Resolve a data file path.

    If the path exists as given, it is used. Otherwise, a relative path is
    looked up inside the default data directory.
    """
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_DATA_DIRECTORY, path)
        if os.path.isfile(candidate):
            return candidate
    return path


def load_array(path, model):
    """Load a matrix from a whitespace-separated TXT file.

    Lines starting with '#' and blank lines are ignored.

    Parameters
    ----------
    path : str
        Path to the data file.
    model : str
        Algorithm name: "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray
        Matrix of float values.

    Raises
    ------
    ValueError
        If the model is unknown or the file content is invalid.
    OSError
        If the file cannot be read.
    """
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    resolved = resolve_path(path)
    try:
        with open(resolved, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"file not found: {path}")
    except IsADirectoryError:
        raise IsADirectoryError(f"path is a directory, not a file: {path}")
    except PermissionError:
        raise PermissionError(f"permission denied when reading: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"file is not a valid text file: {path}")

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"line {lineno}: non-numeric value in matrix data")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                f"line {lineno}: expected {width} values but found {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in file: {path}")

    return np.array(rows, dtype=float)
