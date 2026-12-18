"""Loading matrix data from whitespace-separated TXT files."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


class MatrixFileError(Exception):
    """Error raised when a matrix file cannot be read or parsed."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: "LU", "QR", "HR", "GR" or "URV".
    Lines starting with '#' and blank lines are ignored. Values are
    separated by whitespace. Returns a 2-D numpy float array.
    """
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise MatrixFileError(
            "invalid_model",
            f"unsupported model '{model}'; expected one of {', '.join(VALID_MODELS)}",
        )
    if not path:
        raise MatrixFileError("missing_path", "no input file path was given")
    if not os.path.exists(path):
        raise MatrixFileError("file_not_found", f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise MatrixFileError("is_directory", f"input path is a directory: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except PermissionError:
        raise MatrixFileError("permission_denied", f"permission denied reading '{path}'")
    except UnicodeDecodeError:
        raise MatrixFileError("invalid_encoding", f"file is not valid UTF-8 text: '{path}'")
    except OSError as exc:
        raise MatrixFileError("read_error", f"could not read '{path}': {exc.strerror or exc}")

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
            raise MatrixFileError(
                "invalid_value", f"line {lineno}: non-numeric entry in '{line}'"
            )
        if not all(np.isfinite(values)):
            raise MatrixFileError(
                "invalid_value", f"line {lineno}: non-finite entry in '{line}'"
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise MatrixFileError(
                "ragged_matrix",
                f"line {lineno}: expected {width} values but found {len(values)}",
            )
        rows.append(values)

    if not rows:
        raise MatrixFileError("empty_matrix", f"file contains no matrix data: '{path}'")

    return np.array(rows, dtype=float)


class DataReader:
    """Convenience wrapper around load_array for a single file."""

    def __init__(self, filePath):
        self.filePath = filePath

    def read(self, model):
        return load_array(self.filePath, model)
