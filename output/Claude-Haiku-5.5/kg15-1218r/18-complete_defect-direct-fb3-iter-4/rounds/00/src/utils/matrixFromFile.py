"""Load matrix data from TXT files and manage default data paths."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)


class MatrixFileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""


def _check_model(model):
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'. Valid options: {', '.join(VALID_MODELS)}."
        )
    return model.upper()


def get_default_data_path(model):
    """Return the default data file path for the given algorithm."""
    model = _check_model(model)
    return os.path.join(DEFAULT_DATA_DIR, f"{model.lower()}_matrix.txt")


def load_array(path, model):
    """Read a matrix from a TXT file.

    The file may contain '#' comment lines (and inline '#' comments), blank lines,
    and whitespace- or comma-separated numbers, one matrix row per line.
    model: "LU", "QR", "HR", "GR" or "URV".
    Returns a 2-D numpy float array.
    """
    _check_model(model)

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except FileNotFoundError:
        raise MatrixFileError(f"input file not found: {path}")
    except IsADirectoryError:
        raise MatrixFileError(f"input path is a directory, not a file: {path}")
    except PermissionError:
        raise MatrixFileError(f"permission denied when reading: {path}")
    except UnicodeDecodeError:
        raise MatrixFileError(f"input file is not a valid UTF-8 text file: {path}")
    except OSError as exc:
        raise MatrixFileError(f"cannot read input file {path}: {exc}")

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise MatrixFileError(
                f"non-numeric value on line {line_no} of {path}: {raw.strip()!r}"
            )
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise MatrixFileError(
                f"inconsistent row length on line {line_no} of {path}: "
                f"expected {width} values, got {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise MatrixFileError(f"no matrix data found in {path}")

    return np.array(rows, dtype=float)
