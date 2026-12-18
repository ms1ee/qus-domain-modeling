"""Reading matrix data from text files.

Supported content:
  * numbers separated by spaces and/or commas (TXT or CSV)
  * lines starting with '#' are comments (text after '#' is ignored)
  * blank lines are skipped
"""

import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SPLIT_PATTERN = re.compile(r"[,\s]+")


def load_array(path, model):
    """Load a matrix from `path` as a float numpy array.

    `model` is the algorithm name ("LU", "QR", "HR", "GR" or "URV").
    Raises ValueError for an unknown model or malformed data, and
    FileNotFoundError / OSError for file problems.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Supported: {', '.join(SUPPORTED_MODELS)}"
        )

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"matrix file not found: '{path}'")
    except IsADirectoryError:
        raise IsADirectoryError(f"'{path}' is a directory, not a matrix file")
    except PermissionError:
        raise PermissionError(f"permission denied when reading '{path}'")
    except UnicodeDecodeError as exc:
        raise ValueError(f"matrix file '{path}' is not a valid UTF-8 text file: {exc}")
    except OSError as exc:
        raise OSError(f"could not read matrix file '{path}': {exc}")

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            bad = next(t for t in tokens if not _is_float(t))
            raise ValueError(
                f"invalid numeric value '{bad}' at line {line_no} of '{path}'"
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"inconsistent row length at line {line_no} of '{path}': "
                f"expected {width} values, found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"matrix file '{path}' contains no matrix data")

    return np.array(rows, dtype=float)


def _is_float(token):
    try:
        float(token)
        return True
    except ValueError:
        return False
