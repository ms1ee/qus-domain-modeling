"""Read matrices from whitespace-separated TXT files."""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a text file.

    Lines starting with '#' (and anything after '#') are ignored, as are blank lines.
    Values in each line are separated by whitespace.
    Raises FileNotFoundError / OSError for file problems and ValueError for
    malformed content or an unsupported model name.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    for lineno, line in enumerate(lines, start=1):
        content = line.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.split()
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"line {lineno}: non-numeric value in '{content}'") from None
        rows.append(row)

    if not rows:
        raise ValueError("the file contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"matrix row {idx} has {len(row)} values, expected {width}"
            )

    return np.array(rows, dtype=float)
