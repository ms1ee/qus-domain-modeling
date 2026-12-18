"""Reading matrix data from TXT files."""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: "LU", "QR", "HR", "GR" or "URV".
    The file may contain blank lines and lines starting with '#' as comments.
    Values in a row may be separated by whitespace or commas.
    Returns a 2-D numpy float array.
    Raises ValueError for an unsupported model or malformed content and
    FileNotFoundError / OSError for file problems.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of "
            f"{', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"invalid numeric value on line {line_no} of '{path}'"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"inconsistent number of columns on line {line_no} of "
                    f"'{path}': expected {width}, got {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    return np.array(rows, dtype=float)
