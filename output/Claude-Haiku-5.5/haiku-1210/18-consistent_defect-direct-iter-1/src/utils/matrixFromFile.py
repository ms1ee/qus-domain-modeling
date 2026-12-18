"""Reading matrix data from text files and managing default data paths."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


class DataFileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""


def default_data_dir():
    """Return the default directory where matrix data files are stored."""
    project_root = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    return os.path.join(project_root, "data")


def default_data_path(model):
    """Return the default data file path for the given algorithm name."""
    return os.path.join(default_data_dir(), "%s.csv" % model)


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain '#' comment lines and blank lines. Values may be
    separated by whitespace (space-separated TXT) or commas (default CSV storage).
    model is one of "LU", "QR", "HR", "GR" or "URV"; it is validated and
    used to apply model-specific shape requirements. If path is None, the
    default data path for the model is used.

    Returns a numpy float ndarray. Raises DataFileError on any problem.
    """
    if model not in VALID_MODELS:
        raise DataFileError(
            "unknown model '%s' (valid: %s)" % (model, ", ".join(VALID_MODELS))
        )

    if path is None:
        path = default_data_path(model)

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise DataFileError("data file not found: %s" % path)
    except IsADirectoryError:
        raise DataFileError("path is a directory, not a file: %s" % path)
    except PermissionError:
        raise DataFileError("permission denied reading file: %s" % path)
    except UnicodeDecodeError:
        raise DataFileError("file is not valid UTF-8 text: %s" % path)
    except OSError as e:
        raise DataFileError("cannot read file '%s': %s" % (path, e.strerror or e))

    rows = []
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.replace(",", " ").split()
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise DataFileError(
                "%s:%d: non-numeric value in line: %r" % (path, lineno, stripped)
            )
        if rows and len(row) != len(rows[0]):
            raise DataFileError(
                "%s:%d: inconsistent number of columns (expected %d, got %d)"
                % (path, lineno, len(rows[0]), len(row))
            )
        rows.append(row)

    if not rows:
        raise DataFileError("no matrix data found in file: %s" % path)

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise DataFileError("matrix contains non-finite values: %s" % path)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise DataFileError(
            "QR (Gram-Schmidt) requires rows >= columns, got %dx%d"
            % (A.shape[0], A.shape[1])
        )

    return A
