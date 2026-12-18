"""Load matrices from TXT files."""
import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Read a matrix from a TXT file and return it as a float numpy array.

    Lines starting with '#' are comments (inline '#' comments are stripped);
    blank lines are ignored. Values may be separated by whitespace or commas.

    model: "LU", "QR", "HR", "GR" or "URV".
    """
    key = str(model).upper()
    if key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; choose from {', '.join(SUPPORTED_MODELS)}"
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
        raise ValueError(f"input file is not a valid UTF-8 text file: {path}")

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"invalid numeric value on line {line_no} of '{path}': {raw.strip()}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"matrix file contains no data: {path}")

    width = len(rows[0])
    for idx, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length in '{path}': row {idx + 1} has "
                f"{len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if key == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns; matrix is {A.shape[0]} x {A.shape[1]}"
        )
    return A
