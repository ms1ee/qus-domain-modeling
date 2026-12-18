"""Load matrices from TXT files and manage the default data directory."""

import os
import re

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_INPUT_FILE = "matrix.txt"

_SEPARATOR_PATTERN = re.compile(r"[,\s;]+")


def get_default_data_dir():
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIR


def get_default_input_path():
    """Return the path of the default matrix data file."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE)


def resolve_path(path):
    """Resolve a data file path.

    The path is used as given if it exists. Otherwise, a relative path is
    looked up inside the default data directory.
    Raises FileNotFoundError with a clear message if nothing is found.
    """
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_DATA_DIR, path)
        if os.path.isfile(candidate):
            return candidate
    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory, not a matrix data file")
    raise FileNotFoundError(
        f"input file not found: '{path}' "
        f"(also searched in default data directory '{DEFAULT_DATA_DIR}')"
    )


def load_array(path, model):
    """Load a matrix from a TXT file.

    Parameters
    ----------
    path : str
        Path to the data file. Values may be separated by commas, spaces,
        tabs or semicolons. Lines starting with '#' (and text after '#')
        are comments; blank lines are ignored.
    model : str
        Algorithm name: "LU", "QR", "HR", "GR" or "URV" (case-insensitive).

    Returns
    -------
    numpy.ndarray
        Matrix as a float array of shape (rows, cols).
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid models are: {', '.join(VALID_MODELS)}"
        )

    resolved = resolve_path(path)

    try:
        with open(resolved, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"'{resolved}' is not a valid UTF-8 text file: {exc}") from exc
    except OSError as exc:
        raise OSError(f"cannot read input file '{resolved}': {exc.strerror or exc}") from exc

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _SEPARATOR_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"{resolved}: line {lineno}: non-numeric value in '{raw.strip()}'"
            ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{resolved}: line {lineno}: expected {width} values per row, "
                f"found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"{resolved}: no matrix data found")

    matrix = np.array(rows, dtype=float)
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{resolved}: matrix contains non-finite values")
    return matrix
