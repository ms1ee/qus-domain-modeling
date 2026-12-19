"""Reading matrix data from TXT files and managing the default data path."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


class FileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""

    def __init__(self, file_path, message):
        super().__init__(f"{file_path}: {message}")
        self.file_path = file_path
        self.message = message


class DataStore:
    """Manages the default directory where matrix data files are stored.

    The directory can be overridden with the MATRIX_DATA_DIR environment
    variable. By default it is the 'data' directory at the project root.
    """

    ENV_VAR = "MATRIX_DATA_DIR"

    def __init__(self, default_data_path=None):
        if default_data_path is None:
            default_data_path = os.environ.get(self.ENV_VAR)
        if not default_data_path:
            project_root = os.path.dirname(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            default_data_path = os.path.join(project_root, "data")
        self.default_data_path = default_data_path

    def resolve(self, file_path):
        """Return an existing path for file_path, trying the default directory."""
        if os.path.isfile(file_path):
            return file_path
        if not os.path.isabs(file_path):
            candidate = os.path.join(self.default_data_path, file_path)
            if os.path.isfile(candidate):
                return candidate
        return file_path


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines and blank lines. Values in a row
    may be separated by whitespace and/or commas. The model code must be one
    of LU, QR, HR, GR or URV (case-insensitive).

    Returns a numpy float array of shape (rows, columns).
    """
    model_code = str(model).upper()
    if model_code not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}")

    resolved = DataStore().resolve(str(path))
    if not os.path.exists(resolved):
        raise FileError(path, "file not found")
    if os.path.isdir(resolved):
        raise FileError(path, "path is a directory, not a file")

    try:
        with open(resolved, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError:
        raise FileError(path, "file is not a valid UTF-8 text file")
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise FileError(path, f"cannot read file: {reason}")

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise FileError(path, f"line {line_no}: non-numeric value in '{line}'")
        if not all(np.isfinite(values)):
            raise FileError(path, f"line {line_no}: values must be finite numbers")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise FileError(
                path,
                f"line {line_no}: expected {width} columns but found {len(values)}")
        rows.append(values)

    if not rows:
        raise FileError(path, "no matrix data found in file")

    return np.array(rows, dtype=float)
