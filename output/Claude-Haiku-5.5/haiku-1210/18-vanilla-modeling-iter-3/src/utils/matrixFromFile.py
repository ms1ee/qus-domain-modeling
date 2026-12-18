"""Loading matrix data from whitespace-separated TXT files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file contains space-separated numbers, one matrix row per line.
    Lines starting with '#' (after optional whitespace) and blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.

    Returns a numpy float array.
    Raises ValueError for invalid model names or malformed data,
    FileNotFoundError if the file does not exist, OSError if it cannot be read.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}."
        )

    if not path:
        raise ValueError("No input file path was given.")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Input file not found: '{path}'.")
    if os.path.isdir(path):
        raise ValueError(f"Input path is a directory, not a file: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"Input file '{path}' is not a valid UTF-8 text file.") from exc
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise OSError(f"Cannot read input file '{path}': {reason}.") from exc

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"{path}:{lineno}: non-numeric value in line {line!r}."
            ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{path}:{lineno}: expected {width} columns but found {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"Matrix in '{path}' contains non-finite values.")
    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, but '{path}' has shape {A.shape[0]}x{A.shape[1]}."
        )
    return A
