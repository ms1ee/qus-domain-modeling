"""Load matrices from whitespace-separated TXT files."""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Read a matrix from a text file.

    The file contains space-separated numbers, one matrix row per line.
    Lines starting with '#' (after stripping whitespace) and blank lines are ignored.
    model: one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float array.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"input file not found: '{path}'") from None
    except IsADirectoryError:
        raise OSError(f"input path is a directory, not a file: '{path}'") from None
    except UnicodeDecodeError:
        raise ValueError(f"input file '{path}' is not a valid UTF-8 text file") from None
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise OSError(f"cannot read input file '{path}': {reason}") from exc

    rows = []
    expected_cols = None
    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            values = [float(token) for token in tokens]
        except ValueError:
            raise ValueError(
                f"{path}:{line_no}: non-numeric value in matrix data"
            ) from None
        if expected_cols is None:
            expected_cols = len(values)
        elif len(values) != expected_cols:
            raise ValueError(
                f"{path}:{line_no}: expected {expected_cols} columns but found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"input file '{path}' contains no matrix data")

    matrix = np.array(rows, dtype=float)
    if model == "QR" and matrix.shape[0] < matrix.shape[1]:
        raise ValueError(
            f"QR decomposition requires rows >= columns, got {matrix.shape[0]}x{matrix.shape[1]}"
        )
    return matrix
