"""Read matrix data from TXT files."""

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: "LU", "QR", "HR", "GR" or "URV". URV requires rows >= cols.
    Lines starting with '#' (and text after '#') are treated as comments;
    blank lines are ignored. Values may be separated by whitespace or commas.
    Returns a numpy float ndarray.
    """
    code = str(model).upper() if model is not None else ""
    if code not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid options are {', '.join(VALID_MODELS)}"
        )

    with open(path, "r", encoding="utf-8") as handle:
        lines = handle.readlines()

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0]
        content = content.replace(",", " ").strip()
        if not content:
            continue
        tokens = content.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            bad = next(tok for tok in tokens if not _is_float(tok))
            raise ValueError(f"line {line_no}: invalid number '{bad}'") from None
        rows.append((line_no, row))

    if not rows:
        raise ValueError("the file contains no matrix data")

    width = len(rows[0][1])
    for line_no, row in rows:
        if len(row) != width:
            raise ValueError(
                f"line {line_no}: expected {width} values but found {len(row)}"
            )

    A = np.array([row for _, row in rows], dtype=float)

    if code == "URV" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"URV decomposition requires rows >= cols, got {A.shape[0]}x{A.shape[1]}"
        )

    return A


def _is_float(token):
    try:
        float(token)
        return True
    except ValueError:
        return False
