"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data directory: <project root>/data (project root is the parent of src/).
DEFAULT_DATA_PATH = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)


def resolve_input_path(path):
    """Return an existing file path for `path`.

    If `path` exists as given, it is returned. Otherwise it is looked up in
    the default data directory. If neither exists, `path` is returned unchanged
    so that the caller can report a clear error.
    """
    if os.path.isfile(path):
        return path
    candidate = os.path.join(DEFAULT_DATA_PATH, path)
    if not os.path.isabs(path) and os.path.isfile(candidate):
        return candidate
    return path


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' and blank lines are ignored. Values may be
    separated by whitespace and/or commas. Returns a 2-D numpy float array.

    `model` must be one of "LU", "QR", "HR", "GR" or "URV".
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            "Unsupported model '%s'. Supported models: %s"
            % (model, ", ".join(SUPPORTED_MODELS))
        )

    resolved = resolve_input_path(path)
    if not os.path.exists(resolved):
        raise FileNotFoundError("Input file not found: '%s'" % path)
    if os.path.isdir(resolved):
        raise IsADirectoryError("Input path is a directory, not a file: '%s'" % path)

    try:
        with open(resolved, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise PermissionError("Permission denied when reading file: '%s'" % path)
    except UnicodeDecodeError:
        raise ValueError("File is not a valid UTF-8 text file: '%s'" % path)
    except OSError as e:
        raise OSError("Cannot read file '%s': %s" % (path, e))

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # Strip trailing inline comments.
        if "#" in line:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
        tokens = line.replace(",", " ").split()
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                "Non-numeric value on line %d of '%s': %r" % (line_no, path, raw.strip())
            )
        rows.append(row)

    if not rows:
        raise ValueError("No matrix data found in file: '%s'" % path)

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                "Inconsistent row length in '%s': row 1 has %d values, row %d has %d"
                % (path, width, idx, len(row))
            )

    return np.array(rows, dtype=float)
