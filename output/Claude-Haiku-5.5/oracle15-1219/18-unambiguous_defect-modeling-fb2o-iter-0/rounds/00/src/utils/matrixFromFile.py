"""Reading matrices from TXT files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


class DefaultDataPathManager:
    """Manages the default location of matrix data files."""

    def __init__(self, defaultPath=DEFAULT_DATA_FILE):
        self.defaultPath = defaultPath

    def default_directory(self):
        return os.path.dirname(self.defaultPath)

    def resolve(self, path):
        """Return the path to read. Uses the default path when none is given.

        A relative path that does not exist in the current directory is also
        looked up inside the default data directory.
        """
        if not path:
            return self.defaultPath
        if os.path.isabs(path) or os.path.exists(path):
            return path
        candidate = os.path.join(self.default_directory(), path)
        if os.path.exists(candidate):
            return candidate
        return path


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons.
    Lines starting with '#' (and text after '#') are comments; blank lines are ignored.
    model: one of "LU", "QR", "HR", "GR", "URV".
    Returns a 2-D numpy float array.
    Raises ValueError for invalid model or malformed content, OSError for file problems.
    """
    if model is None or str(model).upper() not in SUPPORTED_MODELS:
        raise ValueError(
            "unsupported model '%s'; expected one of %s"
            % (model, ", ".join(SUPPORTED_MODELS))
        )

    resolved = DefaultDataPathManager().resolve(path)
    rows = []
    width = None

    with open(resolved, "r", encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(line) if t]
            try:
                row = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    "%s: line %d contains a non-numeric value" % (resolved, lineno)
                )
            if width is None:
                width = len(row)
            elif len(row) != width:
                raise ValueError(
                    "%s: line %d has %d values but previous rows have %d"
                    % (resolved, lineno, len(row), width)
                )
            rows.append(row)

    if not rows:
        raise ValueError("%s: no matrix data found" % resolved)

    array = np.array(rows, dtype=float)
    if not np.all(np.isfinite(array)):
        raise ValueError("%s: matrix contains non-finite values" % resolved)
    return array
