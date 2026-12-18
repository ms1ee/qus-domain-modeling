"""Loading matrices from whitespace-separated TXT files."""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file and return it as a float numpy array.

    Lines starting with '#' (after optional whitespace) and blank lines are ignored.
    Values are separated by spaces/tabs.
    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.

    Raises FileNotFoundError / OSError for file problems and ValueError for
    malformed content or an unsupported model.
    """
    model_name = str(model).strip().upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"file not found: {path}")
    except IsADirectoryError:
        raise ValueError(f"path is a directory, not a file: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"file is not a valid UTF-8 text file: {path}")

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"non-numeric value on line {line_no} of '{path}'")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"inconsistent number of columns on line {line_no} of '{path}' "
                f"(expected {width}, got {len(values)})"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array(rows, dtype=float)
    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]} x {A.shape[1]}"
        )
    return A
