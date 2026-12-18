"""Reading matrix data from TXT/CSV files."""

from typing import List

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a file.

    Values may be separated by whitespace (space-separated TXT) or commas
    (comma-separated storage format). Lines starting with '#' and blank
    lines are ignored. `model` must be one of LU, QR, HR, GR, URV.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model {model!r}; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows: List[List[float]] = []
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(",") if "," in line else line.split()
            tokens = [p.strip() for p in parts if p.strip()]
            try:
                row = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(f"line {lineno}: non-numeric value in {line!r}") from None
            if not row:
                continue
            if rows and len(row) != len(rows[0]):
                raise ValueError(
                    f"line {lineno}: expected {len(rows[0])} values, found {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError("no matrix data found in file")
    return np.array(rows, dtype=float)
