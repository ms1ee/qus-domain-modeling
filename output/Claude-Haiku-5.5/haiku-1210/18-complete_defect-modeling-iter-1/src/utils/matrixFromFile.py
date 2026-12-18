"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np

ALGORITHMS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")


class DataStoragePath:
    """Provides the default data storage location for matrix input files."""

    defaultPath = DEFAULT_DATA_DIR

    @staticmethod
    def default_file_for(model):
        return os.path.join(DataStoragePath.defaultPath, f"{model.lower()}_input.txt")


def default_path(model):
    """Return the default input file path for the given algorithm code."""
    return DataStoragePath.default_file_for(_validate_model(model))


def _validate_model(model):
    if not isinstance(model, str) or model.upper() not in ALGORITHMS:
        raise ValueError(
            f"Unknown model '{model}'. Valid models: {', '.join(ALGORITHMS)}."
        )
    return model.upper()


def _parse_matrix_lines(lines):
    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = [t for t in line.replace(",", " ").split() if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"Invalid numeric value on line {lineno}: {raw.strip()!r}")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"Inconsistent row length on line {lineno}: expected {width} "
                f"values, found {len(values)}."
            )
        rows.append(values)
    if not rows:
        raise ValueError("The matrix file contains no matrix data.")
    return rows


def load_array(path, model):
    """Load a matrix from a TXT file.

    path:  file path; if None, the default data path for the model is used.
    model: "LU", "QR", "HR", "GR" or "URV".

    Returns a numpy float ndarray. Lines starting with '#' (or containing a
    trailing '#' comment) and blank lines are ignored.
    """
    model_key = _validate_model(model)
    if path is None:
        path = default_path(model_key)

    if not os.path.exists(path):
        raise FileNotFoundError(f"Input file not found: '{path}'.")
    if os.path.isdir(path):
        raise IsADirectoryError(f"Input path is a directory, not a file: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"Permission denied when reading '{path}'.")
    except UnicodeDecodeError:
        raise ValueError(f"File '{path}' is not a valid UTF-8 text file.")
    except OSError as exc:
        raise OSError(f"Could not read '{path}': {exc.strerror or exc}.")

    rows = _parse_matrix_lines(lines)
    return np.array(rows, dtype=float)
