"""Load matrices from text files."""

import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain '#' comment lines and blank lines. Values are
    separated by whitespace (or commas, to accept comma-separated files).
    `model` is one of "LU", "QR", "HR", "GR" or "URV" and determines
    additional shape requirements (LU requires a square matrix,
    QR requires rows >= columns).

    Returns a numpy float ndarray.
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"Unknown model '{model}'. Valid models: {', '.join(VALID_MODELS)}."
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"Matrix file not found: '{path}'.")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Matrix path is not a regular file: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except PermissionError as exc:
        raise PermissionError(f"Permission denied when reading '{path}'.") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"File '{path}' is not a valid UTF-8 text file.") from exc
    except OSError as exc:
        raise OSError(f"Cannot read matrix file '{path}': {exc}") from exc

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [tok for tok in re.split(r"[,\s]+", line) if tok]
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"{path}:{lineno}: non-numeric value in line: '{line}'."
            ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{path}:{lineno}: row has {len(values)} values, "
                f"expected {width}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"File '{path}' contains no matrix data.")

    A = np.array(rows, dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}."
        )
    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR decomposition requires rows >= columns, got {A.shape[0]}x{A.shape[1]}."
        )

    return A
