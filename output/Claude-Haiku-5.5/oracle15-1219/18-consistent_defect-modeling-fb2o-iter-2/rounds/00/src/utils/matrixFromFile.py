"""Reading matrix data from text files."""
import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


def _parse_line(line):
    """Split a data line on commas if present, otherwise on whitespace."""
    if "," in line:
        return [token.strip() for token in line.split(",") if token.strip() != ""]
    return line.split()


def load_array(path, model):
    """Load a matrix from a text file.

    Lines starting with '#' and blank lines are ignored. Values may be
    separated by whitespace (TXT format) or commas (comma-separated storage).
    The model argument must be one of LU, QR, HR, GR or URV.
    Returns a 2-D numpy float array.
    """
    if model is None or str(model).upper() not in VALID_MODELS:
        raise ValueError(f"Unknown model '{model}'. Valid models: {', '.join(VALID_MODELS)}.")

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if line == "" or line.startswith("#"):
            continue
        tokens = _parse_line(line)
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"Invalid numeric value on line {line_no} of '{path}'.")
        if not values:
            continue
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"Inconsistent row length on line {line_no} of '{path}': "
                f"expected {width} values, found {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    return np.array(rows, dtype=float)
