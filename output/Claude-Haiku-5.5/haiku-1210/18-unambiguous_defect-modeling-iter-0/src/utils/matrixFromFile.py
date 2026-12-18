"""Load matrices from TXT files."""

import os
import re

import numpy as np

from utils.config import DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def resolve_data_path(path=None):
    """Resolve the input file path.

    - None: use the default data file in the default data directory.
    - existing path: used as given.
    - otherwise: looked up inside the default data directory.
    """
    if path is None:
        candidate = os.path.join(DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE)
        if not os.path.isfile(candidate):
            raise FileNotFoundError(
                f"No input file given and default data file not found: {candidate}"
            )
        return candidate
    if os.path.isfile(path):
        return os.path.abspath(path)
    alternative = os.path.join(DEFAULT_DATA_DIR, path)
    if os.path.isfile(alternative):
        return alternative
    raise FileNotFoundError(
        f"Input file not found: {path} (also searched in {DEFAULT_DATA_DIR})"
    )


def load_array(path, model):
    """Load a matrix from a TXT file as a 2-D float numpy array.

    Values may be separated by whitespace, commas or semicolons. Lines that
    start with '#' (and text after '#') are ignored, as are blank lines.
    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.
    """
    model_code = str(model).upper() if model is not None else ""
    if model_code not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Supported: {', '.join(SUPPORTED_MODELS)}"
        )

    if not os.path.isfile(path):
        raise FileNotFoundError(f"Matrix data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"Matrix data file is not a valid text file: {path} ({exc})")
    except OSError as exc:
        raise OSError(f"Cannot read matrix data file {path}: {exc}")

    rows = []
    for lineno, line in enumerate(lines, start=1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        text = text.split("#", 1)[0].strip()
        if not text:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(text) if t]
        values = []
        for token in tokens:
            try:
                value = float(token)
            except ValueError:
                raise ValueError(
                    f"{path}, line {lineno}: non-numeric value '{token}'"
                )
            if not np.isfinite(value):
                raise ValueError(
                    f"{path}, line {lineno}: non-finite value '{token}'"
                )
            values.append(value)
        if rows and len(values) != len(rows[0]):
            raise ValueError(
                f"{path}, line {lineno}: expected {len(rows[0])} values, "
                f"found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in file: {path}")

    matrix = np.array(rows, dtype=float)
    if model_code == "LU" and matrix.shape[0] != matrix.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got "
            f"{matrix.shape[0]}x{matrix.shape[1]}"
        )
    return matrix
