"""Load matrices from text files."""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain space-separated (or comma-separated) numeric values,
    one matrix row per line. Lines starting with '#' and blank lines are ignored.

    Parameters
    ----------
    path : str
        Path to the data file.
    model : str
        Decomposition model code: "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray
        Matrix of float values.

    Raises
    ------
    ValueError
        If the model is unsupported or the file content is not a valid matrix.
    OSError
        If the file cannot be read.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            try:
                row = [float(token) for token in tokens]
            except ValueError:
                raise ValueError(f"{path}: line {lineno}: non-numeric value in matrix data")
            if width is None:
                width = len(row)
            elif len(row) != width:
                raise ValueError(
                    f"{path}: line {lineno}: expected {width} values but found {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    return np.array(rows, dtype=float)
