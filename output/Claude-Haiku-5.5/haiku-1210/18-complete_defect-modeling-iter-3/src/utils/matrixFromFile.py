"""Reading matrix data from TXT files."""
import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines (and inline '#' comments) and
    blank lines. Values are separated by whitespace and/or commas.
    model is one of "LU", "QR", "HR", "GR" or "URV". For "QR" the matrix
    must have at least as many rows as columns.

    Returns a 2-D numpy float array.
    Raises ValueError for invalid model or malformed data, and OSError
    (FileNotFoundError) for file access problems.
    """
    model_key = str(model).upper() if model is not None else ""
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; supported: {', '.join(SUPPORTED_MODELS)}")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"input file not found: {path}")
    except IsADirectoryError:
        raise OSError(f"input path is a directory, not a file: {path}")
    except PermissionError:
        raise OSError(f"permission denied when reading input file: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"input file is not a valid UTF-8 text file: {path}")
    except OSError as exc:
        raise OSError(f"cannot read input file '{path}': {exc.strerror or exc}")

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
        tokens = line.replace(",", " ").split()
        try:
            row = [float(token) for token in tokens]
        except ValueError:
            raise ValueError(
                f"{path}:{lineno}: non-numeric value in matrix data: '{line}'")
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in file: {path}")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"{path}: inconsistent row length: row 1 has {width} values, "
                f"row {idx} has {len(row)}")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"matrix data contains non-finite values: {path}")

    if model_key == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]} x {A.shape[1]}")

    return A
