"""Reading matrix data from TXT files."""

import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: "LU", "QR", "HR", "GR" or "URV".
    Lines starting with '#' (after optional whitespace) are comments; inline
    '#' comments are ignored; blank lines are skipped. Values may be separated
    by whitespace or commas.

    Returns a numpy float ndarray.
    Raises ValueError for invalid model, malformed content or incompatible shape,
    and OSError subclasses for file access problems.
    """
    model_name = str(model).upper() if model is not None else ""
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}."
        )

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"Matrix file not found: '{path}'.") from None
    except IsADirectoryError:
        raise IsADirectoryError(f"Expected a file but found a directory: '{path}'.") from None
    except PermissionError:
        raise PermissionError(f"Permission denied when reading: '{path}'.") from None
    except UnicodeDecodeError:
        raise ValueError(f"Matrix file '{path}' is not a valid UTF-8 text file.") from None

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in re.split(r"[,\s]+", content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"Non-numeric value on line {line_no} of '{path}': {raw.strip()!r}."
            ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"Inconsistent number of columns on line {line_no} of '{path}': "
                f"expected {width}, got {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"Matrix file '{path}' contains no matrix data.")

    A = np.array(rows, dtype=float)

    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, but the matrix is "
            f"{A.shape[0]}x{A.shape[1]}."
        )

    return A
