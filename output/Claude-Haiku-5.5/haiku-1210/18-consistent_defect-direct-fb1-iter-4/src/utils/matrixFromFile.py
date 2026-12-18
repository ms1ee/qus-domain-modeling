"""Loading matrix data from text files and managing default data paths."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(_SRC_DIR), "data")


def default_path(model):
    """Return the default data file path for a decomposition model.

    Default files are stored under DEFAULT_DATA_DIR as comma-separated values,
    named '<model>.csv' in lower case (e.g. data/lu.csv).
    """
    if model is None or str(model).upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model {model!r}; expected one of "
            + ", ".join(SUPPORTED_MODELS)
        )
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).lower()}.csv")


def load_array(path, model):
    """Load a matrix from a text file and return it as a numpy float array.

    model: "LU", "QR", "HR", "GR" or "URV".
    path: file path. If None, the default data path for the model is used.

    The file may contain space-separated (or comma-separated) numeric values,
    one matrix row per line. Lines beginning with '#' and blank lines are
    ignored.
    """
    if model is None or str(model).upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model {model!r}; expected one of "
            + ", ".join(SUPPORTED_MODELS)
        )
    if path is None:
        path = default_path(model)

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: '{path}'")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but got a directory: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError as exc:
        raise PermissionError(f"permission denied reading '{path}'") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"file '{path}' is not a valid UTF-8 text file") from exc
    except OSError as exc:
        raise OSError(f"could not read '{path}': {exc.strerror or exc}") from exc

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"invalid numeric value on line {lineno} of '{path}': {stripped!r}"
            ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"inconsistent number of columns on line {lineno} of '{path}': "
                f"expected {width}, got {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    return np.array(rows, dtype=float)
