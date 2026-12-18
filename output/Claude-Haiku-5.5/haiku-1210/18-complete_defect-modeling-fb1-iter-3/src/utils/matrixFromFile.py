"""Reading matrix data from TXT files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file and return it as a float numpy array.

    The file may contain '#' comment lines and blank lines. Values may be
    separated by whitespace or commas. `model` is one of LU, QR, HR, GR, URV;
    LU requires a square matrix.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unknown model '{model}'. Supported: {', '.join(SUPPORTED_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"Matrix file not found: {path}")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Matrix path is not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"Matrix file '{path}' is not valid UTF-8 text: {exc.reason}"
        ) from exc
    except PermissionError as exc:
        raise OSError(f"Permission denied reading '{path}'") from exc
    except OSError as exc:
        raise OSError(f"Cannot read '{path}': {exc.strerror or exc}") from exc

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
        tokens = line.replace(",", " ").split()
        try:
            values = [float(token) for token in tokens]
        except ValueError:
            raise ValueError(
                f"{path}:{lineno}: non-numeric value in matrix data: {line!r}"
            ) from None
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'")

    width = len(rows[0])
    for lineno_index, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"{path}: inconsistent row length: row {lineno_index + 1} has "
                f"{len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"{path}: matrix contains non-finite values")

    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU requires a square matrix, but '{path}' has shape "
            f"{A.shape[0]}x{A.shape[1]}"
        )

    return A
