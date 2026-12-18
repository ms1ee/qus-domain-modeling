"""Read matrix data from TXT files."""
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_DELIMITER_PATTERN = re.compile(r"[,\s;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (after optional whitespace) and blank lines are
    ignored. Values may be separated by whitespace, commas or semicolons.
    model is one of "LU", "QR", "HR", "GR" or "URV".
    Returns a 2-D numpy float array.
    """
    model_name = str(model).strip().upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of "
            + ", ".join(SUPPORTED_MODELS)
        )

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"input file not found: '{path}'")
    except IsADirectoryError:
        raise IsADirectoryError(f"input path is a directory, not a file: '{path}'")
    except PermissionError:
        raise PermissionError(f"permission denied reading file: '{path}'")
    except UnicodeDecodeError:
        raise ValueError(f"input file is not a valid UTF-8 text file: '{path}'")
    except OSError as exc:
        raise OSError(f"cannot read input file '{path}': {exc}")

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"invalid numeric value on line {line_no} of '{path}': {raw.strip()!r}"
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"inconsistent row length on line {line_no} of '{path}': "
                f"expected {width} values, found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    matrix = np.array(rows, dtype=float)
    m, n = matrix.shape
    if model_name == "QR" and m < n:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {m} x {n}"
        )
    return matrix
