"""Load matrices from whitespace-separated text files."""

import numpy as np

from errors import FileError

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def _parse_matrix_text(text, path):
    rows = []
    width = None
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = line.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise FileError(path, f"line {lineno}: non-numeric value in {raw.strip()!r}")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise FileError(
                path,
                f"line {lineno}: expected {width} values per row, found {len(row)}",
            )
        rows.append(row)
    if not rows:
        raise FileError(path, "no matrix data found in file")
    return rows


def load_array(path, model):
    """Load a matrix from a text file.

    Values are whitespace-separated. Lines starting with '#' (and text after
    '#') are comments; blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix and
    QR (Gram-Schmidt) requires rows >= columns.

    Returns a numpy float array.
    """
    code = str(model).strip().upper() if model is not None else ""
    if code not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model {model!r}; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        raise FileError(path, "file does not exist")
    except IsADirectoryError:
        raise FileError(path, "path is a directory, not a file")
    except PermissionError:
        raise FileError(path, "permission denied")
    except UnicodeDecodeError:
        raise FileError(path, "file is not valid UTF-8 text")
    except OSError as exc:
        raise FileError(path, f"cannot read file: {exc.strerror or exc}")

    rows = _parse_matrix_text(text, path)
    A = np.array(rows, dtype=float)

    if not np.all(np.isfinite(A)):
        raise FileError(path, "matrix contains non-finite values (nan or inf)")

    m, n = A.shape
    if code == "LU" and m != n:
        raise ValueError(f"LU requires a square matrix, got {m}x{n}")
    if code == "QR" and m < n:
        raise ValueError(f"QR (Gram-Schmidt) requires rows >= columns, got {m}x{n}")

    return A
