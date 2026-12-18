"""Reading matrix data from TXT files and managing default data storage."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
DEFAULT_INPUT_FILENAME = "matrix.txt"

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")
_PROJECT_ROOT = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
DEFAULT_STORAGE_PATH = os.path.join(_PROJECT_ROOT, "data")


class DataManager:
    """Manages the default storage location of matrix data files."""

    def __init__(self, default_storage_path=None):
        self.default_storage_path = default_storage_path or DEFAULT_STORAGE_PATH

    def default_file(self):
        return os.path.join(self.default_storage_path, DEFAULT_INPUT_FILENAME)

    def resolve_path(self, path):
        """Resolve a user-supplied path.

        None -> the default matrix file in the default storage path.
        Existing paths are used as given; otherwise the path is looked up
        relative to the default storage path.
        """
        if path is None:
            return self.default_file()
        if os.path.isabs(path) or os.path.exists(path):
            return path
        candidate = os.path.join(self.default_storage_path, path)
        if os.path.exists(candidate):
            return candidate
        return path


class DataFile:
    """A matrix data file on disk."""

    def __init__(self, path):
        self.path = path

    def load(self, model=None):
        return load_array(self.path, model)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons, tabs or spaces. Lines starting
    with '#' (and text after '#') are comments; blank lines are ignored.

    model: "LU", "QR", "HR", "GR", "URV", or None for no algorithm-specific checks.
    Raises FileNotFoundError, IsADirectoryError, PermissionError, OSError or
    ValueError with a descriptive message.
    """
    if model is not None and model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but found a directory: {path}")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"file is not a valid UTF-8 text file: {path}") from exc

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"line {lineno}: non-numeric value in '{content}'"
            ) from None
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in {path}")

    width = len(rows[0])
    for lineno_index, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: row {lineno_index + 1} has {len(row)} "
                f"values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"matrix contains non-finite values: {path}")

    if model == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )
    return A
