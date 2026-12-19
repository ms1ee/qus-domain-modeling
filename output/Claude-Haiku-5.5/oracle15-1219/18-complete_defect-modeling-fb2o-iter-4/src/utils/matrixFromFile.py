import math
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_SPLIT_PATTERN = re.compile(r"[\s,]+")


def load_array(path, model):
    """Load a matrix from a TXT file as a numpy float array.

    Lines starting with '#' are comments (inline '#' comments are also
    stripped); blank lines are ignored. Values may be separated by
    whitespace and/or commas. `model` is one of "LU", "QR", "HR", "GR", "URV"
    and determines the shape constraints checked on the data.
    """
    model_name = str(model).upper() if model is not None else ""
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; supported: " + ", ".join(SUPPORTED_MODELS)
        )

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"matrix file not found: {path}") from None
    except IsADirectoryError:
        raise IsADirectoryError(f"matrix path is a directory, not a file: {path}") from None
    except PermissionError:
        raise PermissionError(f"permission denied when reading matrix file: {path}") from None
    except UnicodeDecodeError:
        raise ValueError(f"matrix file is not a valid UTF-8 text file: {path}") from None
    except OSError as exc:
        raise OSError(f"cannot read matrix file {path}: {exc}") from None

    rows = []
    expected_cols = None
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"non-numeric value on line {line_no} of {path}: {raw.strip()!r}"
            ) from None
        for v in values:
            if not math.isfinite(v):
                raise ValueError(f"non-finite value on line {line_no} of {path}")
        if expected_cols is None:
            expected_cols = len(values)
        elif len(values) != expected_cols:
            raise ValueError(
                f"inconsistent row length on line {line_no} of {path}: "
                f"expected {expected_cols} values, found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"matrix file contains no data: {path}")

    A = np.array(rows, dtype=float)

    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]} x {A.shape[1]}"
        )

    return A
