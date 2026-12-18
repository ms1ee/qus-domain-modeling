"""Loading matrix data from text files."""

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


def _parse_line(line):
    """Split a data line on commas if present, otherwise on whitespace."""
    if "," in line:
        tokens = [t.strip() for t in line.split(",")]
        tokens = [t for t in tokens if t != ""]
    else:
        tokens = line.split()
    return tokens


def load_array(path, model):
    """Load a matrix from a text file.

    Accepts space-separated (or comma-separated) numeric values, one matrix row per line.
    Lines beginning with '#' (after leading whitespace) and blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Returns a 2-D numpy float array.
    Raises ValueError for an invalid model name or malformed data,
    FileNotFoundError / OSError for file access problems.
    """
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise ValueError("unsupported model '{}'".format(model))

    rows = []
    expected_cols = None
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            stripped = raw.strip()
            if stripped == "" or stripped.startswith("#"):
                continue
            tokens = _parse_line(stripped)
            if not tokens:
                continue
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError("non-numeric value on line {}".format(line_no))
            if expected_cols is None:
                expected_cols = len(values)
            elif len(values) != expected_cols:
                raise ValueError(
                    "line {} has {} values, expected {}".format(
                        line_no, len(values), expected_cols))
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")
    return np.array(rows, dtype=float)
