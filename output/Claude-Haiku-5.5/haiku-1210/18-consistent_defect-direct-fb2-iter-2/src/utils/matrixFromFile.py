"""Load matrices from text files and manage default data paths."""

import os
import re
from pathlib import Path

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = _PROJECT_ROOT / "data"

_SEPARATOR = re.compile(r"[,\s]+")


def default_data_path(model):
    """Return the default data file path for a given algorithm name."""
    name = _normalize_model(model)
    return DEFAULT_DATA_DIR / f"{name.lower()}.txt"


def _normalize_model(model):
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of: "
            + ", ".join(SUPPORTED_MODELS)
        )
    return model.upper()


def load_array(path, model):
    """Load a matrix from a text file and return it as a numpy float array.

    Values may be separated by spaces (or commas). Lines starting with '#'
    are treated as comments and blank lines are ignored. If ``path`` is None,
    the default data file for ``model`` is used.
    """
    _normalize_model(model)

    if path is None:
        path = default_data_path(model)
    path = os.fspath(path)

    if not os.path.exists(path):
        raise FileNotFoundError(2, "No such file", path)

    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _SEPARATOR.split(line) if t]
            try:
                row = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric value on line {lineno} of '{path}'"
                ) from None
            rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length in '{path}': row {idx} has "
                f"{len(row)} values, expected {width}"
            )

    return np.array(rows, dtype=float)
