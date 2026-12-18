"""Reading matrix data from TXT files and managing the default data path."""

import os

import numpy as np

MODELS = ("LU", "QR", "HR", "GR", "URV")


def get_default_data_path():
    """Return the default location of the matrix data file (src/data/matrix.txt)."""
    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(src_dir, "data", "matrix.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines and blank lines. Each data line
    holds whitespace- or comma-separated numbers; all rows must have the same
    number of columns. `model` is one of "LU", "QR", "HR", "GR", "URV" and
    determines shape requirements (QR requires rows >= columns).

    Returns a numpy float ndarray.
    """
    if model not in MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(MODELS)}"
        )
    if path is None:
        raise FileNotFoundError("no input file path given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"input path is not a file: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"input file '{path}' is not a valid text file: {exc}") from exc
    except OSError as exc:
        raise OSError(f"cannot read input file '{path}': {exc.strerror or exc}") from exc

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"{path}: line {line_no}: non-numeric value in '{stripped}'"
            ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{path}: line {line_no}: expected {width} values but found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"input file '{path}' contains no matrix data")

    A = np.array(rows, dtype=float)
    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR decomposition requires rows >= columns, but matrix is {A.shape[0]}x{A.shape[1]}"
        )
    return A
