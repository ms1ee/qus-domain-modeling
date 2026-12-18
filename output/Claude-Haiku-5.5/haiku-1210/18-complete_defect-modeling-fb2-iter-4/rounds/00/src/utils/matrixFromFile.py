"""Reading matrix data from TXT files and managing the default data path."""
import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)


def resolve_input_path(path):
    """Return an existing path for the given input.

    If the path does not exist as given and is relative, the default data
    directory is searched. Otherwise the original path is returned so that
    load_array can report a clear error.
    """
    if os.path.exists(path) or os.path.isabs(path):
        return path
    candidate = os.path.join(DEFAULT_DATA_DIR, path)
    if os.path.exists(candidate):
        return candidate
    return path


def load_array(path, model):
    """Load a matrix from a TXT file as a float numpy array.

    Lines beginning with '#' (after optional whitespace) are comments, blank
    lines are ignored, and values may be separated by whitespace or commas.
    model is one of "LU", "QR", "HR", "GR" or "URV"; LU requires a square matrix.
    """
    model_name = str(model).strip().upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise ValueError(f"input path is a directory, not a file: '{path}'")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            if "#" in text:
                text = text.split("#", 1)[0].strip()
                if not text:
                    continue
            tokens = text.replace(",", " ").split()
            values = []
            for token in tokens:
                try:
                    values.append(float(token))
                except ValueError:
                    raise ValueError(
                        f"line {lineno}: non-numeric value '{token}' in '{path}'"
                    ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values per row, found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"file '{path}' contains no matrix data")

    A = np.array(rows, dtype=float)
    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]} x {A.shape[1]}"
        )
    return A
