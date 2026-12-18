"""Load matrix data from whitespace-separated TXT files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)
DEFAULT_DATA_FILE = "matrix.txt"


def get_default_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file is whitespace-separated. Lines beginning with '#' (after
    leading whitespace) are treated as comments, and blank lines are ignored.

    model must be one of "LU", "QR", "HR", "GR" or "URV".

    Returns a 2-D numpy float array. Raises ValueError with a descriptive
    message for an invalid model, unreadable file, or malformed content.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            "Unsupported model '{}'. Supported models: {}.".format(
                model, ", ".join(SUPPORTED_MODELS)
            )
        )
    if path is None or str(path).strip() == "":
        raise ValueError("No input file path was given.")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise ValueError("Input file not found: '{}'.".format(path))
    except IsADirectoryError:
        raise ValueError("Input path is a directory, not a file: '{}'.".format(path))
    except PermissionError:
        raise ValueError("Permission denied when reading file: '{}'.".format(path))
    except UnicodeDecodeError:
        raise ValueError("Input file is not a valid UTF-8 text file: '{}'.".format(path))
    except OSError as exc:
        raise ValueError("Cannot read input file '{}': {}.".format(path, exc))

    rows = []
    expected_cols = None
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if stripped == "" or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        values = []
        for tok in tokens:
            try:
                values.append(float(tok))
            except ValueError:
                raise ValueError(
                    "Invalid numeric value '{}' on line {} of '{}'.".format(
                        tok, line_no, path
                    )
                )
        if expected_cols is None:
            expected_cols = len(values)
        elif len(values) != expected_cols:
            raise ValueError(
                "Inconsistent number of columns on line {} of '{}': expected {}, got {}.".format(
                    line_no, path, expected_cols, len(values)
                )
            )
        rows.append(values)

    if not rows:
        raise ValueError("No matrix data found in '{}'.".format(path))

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError("Matrix contains non-finite values in '{}'.".format(path))
    return A
