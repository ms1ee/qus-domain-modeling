"""Reading matrix data from TXT files and default storage path management."""

import os
from typing import List

import numpy as np


ALLOWED_MODELS = ("LU", "QR", "HR", "GR", "URV")
DEFAULT_DATA_DIRECTORY = "data"


def get_default_directory() -> str:
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIRECTORY


def _resolve_path(path: str) -> str:
    if os.path.isfile(path):
        return path
    candidate = os.path.join(get_default_directory(), path)
    if not os.path.isabs(path) and os.path.isfile(candidate):
        return candidate
    raise FileNotFoundError(f"matrix file not found: '{path}'")


def _split_values(line: str) -> List[str]:
    if "," in line:
        return [tok.strip() for tok in line.split(",") if tok.strip() != ""]
    return line.split()


def load_array(path, model):
    """Load a matrix from a TXT file and return it as a float numpy array.

    Values are space-separated (commas are tolerated). Lines starting with '#'
    and blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV" (validated).
    """
    model_key = str(model).strip().upper()
    if model_key not in ALLOWED_MODELS:
        raise ValueError(
            f"unsupported model '{model}', expected one of {', '.join(ALLOWED_MODELS)}"
        )

    if not path:
        raise FileNotFoundError("no input file path given")

    resolved = _resolve_path(str(path))

    rows: List[List[float]] = []
    with open(resolved, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            stripped = raw.strip()
            if stripped == "" or stripped.startswith("#"):
                continue
            tokens = _split_values(stripped)
            row: List[float] = []
            for tok in tokens:
                try:
                    row.append(float(tok))
                except ValueError:
                    raise ValueError(
                        f"invalid numeric value '{tok}' at line {line_no} of '{resolved}'"
                    ) from None
            if not row:
                continue
            if rows and len(row) != len(rows[0]):
                raise ValueError(
                    f"inconsistent row length at line {line_no} of '{resolved}': "
                    f"expected {len(rows[0])} values, got {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{resolved}'")

    return np.array(rows, dtype=float)
