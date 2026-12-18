import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")


def default_data_path(model):
    """Default stored data file for a model (comma-separated values)."""
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}.csv")


def _normalize_model(model):
    key = str(model).upper()
    if key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    return key


def load_array(path, model):
    """
    Load a matrix from a text file.

    Accepts space-separated values (and comma-separated values, as stored by
    default). Lines starting with '#' and blank lines are ignored.
    If path is None, the default data file for the model is used.
    Returns a 2-D numpy float array.
    """
    model_key = _normalize_model(model)
    if path is None:
        path = default_data_path(model_key)

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: '{path}'")
    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory, not a matrix data file")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "," in line:
                tokens = [t.strip() for t in line.split(",")]
            else:
                tokens = line.split()
            values = []
            for tok in tokens:
                try:
                    values.append(float(tok))
                except ValueError:
                    raise ValueError(
                        f"{path}:{lineno}: non-numeric value {tok!r}"
                    ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"{path}:{lineno}: expected {width} values per row, got {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"'{path}' contains no matrix data")

    return np.array(rows, dtype=float)
