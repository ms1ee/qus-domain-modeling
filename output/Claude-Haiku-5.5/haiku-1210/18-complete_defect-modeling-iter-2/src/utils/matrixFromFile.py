import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines (and inline '#' comments), blank
    lines, and numeric values separated by whitespace and/or commas.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.
    Returns a numpy float array.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of: {', '.join(SUPPORTED_MODELS)}"
        )

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"matrix file not found: '{path}'")
    except IsADirectoryError:
        raise ValueError(f"'{path}' is a directory, not a matrix file")
    except PermissionError:
        raise ValueError(f"permission denied when reading '{path}'")
    except UnicodeDecodeError:
        raise ValueError(f"'{path}' is not a valid UTF-8 text file")

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"line {lineno} of '{path}' contains a non-numeric value")
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length in '{path}': data row {idx} has "
                f"{len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, but '{path}' is "
            f"{A.shape[0]} x {A.shape[1]}"
        )

    return A
