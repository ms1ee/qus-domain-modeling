"""Load matrix data from space-separated TXT files."""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Read a matrix from a TXT file and return it as a numpy float array.

    The file may contain blank lines and comment lines starting with '#'.
    Values in a row are separated by whitespace. For model "LU" the matrix
    must be square.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"input file not found: {path}")
    except IsADirectoryError:
        raise IsADirectoryError(f"input path is a directory, not a file: {path}")
    except PermissionError:
        raise PermissionError(f"permission denied when reading: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"input file is not a valid text file: {path}")
    except OSError as exc:
        raise OSError(f"cannot read input file {path}: {exc.strerror or exc}")

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.split("#", 1)[0].strip() if "#" in raw else raw.strip()
        if not line:
            continue
        tokens = line.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"line {lineno}: non-numeric value in matrix data")
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in file: {path}")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: first row has {width} values, "
                f"row {idx} has {len(row)} values"
            )

    A = np.array(rows, dtype=float)
    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )
    return A
