import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """
    Read a numeric matrix from a TXT file.

    Lines starting with '#' (and inline text after '#') are comments; blank
    lines are ignored. Values may be separated by whitespace or commas.
    model: "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float array.
    """
    model_code = str(model).strip().upper() if model is not None else ""
    if model_code not in VALID_MODELS:
        raise ValueError("unknown model '%s'; expected one of %s"
                         % (model, ", ".join(VALID_MODELS)))

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError("matrix file not found: %s" % path)
    except IsADirectoryError:
        raise OSError("'%s' is a directory, not a matrix file" % path)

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
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError("line %d: non-numeric value in matrix data" % lineno)
        rows.append(row)

    if not rows:
        raise ValueError("no matrix data found in '%s'" % path)

    width = len(rows[0])
    for lineno, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                "inconsistent row length in '%s': expected %d values, found %d"
                % (path, width, len(row)))

    A = np.array(rows, dtype=float)
    if model_code == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError("QR (Gram-Schmidt) requires a matrix with rows >= columns")
    return A
