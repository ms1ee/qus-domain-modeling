import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def get_default_data_dir() -> str:
    """Returns the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIR


def resolve_file_path(path: str) -> str:
    """Resolves a relative file name against the default data directory
    when it does not exist in the current working directory."""
    if os.path.isfile(path) or os.path.isabs(path):
        return path
    candidate = os.path.join(DEFAULT_DATA_DIR, path)
    if os.path.isfile(candidate):
        return candidate
    return path


def load_array(path, model):
    """Loads a matrix from a TXT file.

    Lines starting with '#' (and text after '#') are comments; blank lines
    are ignored. Values may be separated by whitespace or commas.
    model: one of "LU", "QR", "HR", "GR", "URV".
    Returns a numpy float array.
    """
    if not isinstance(model, str) or model.strip().upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; supported: " + ", ".join(SUPPORTED_MODELS))

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: '{path}'")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but got a directory: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"file is not a valid UTF-8 text file: {exc}") from exc
    except PermissionError as exc:
        raise PermissionError(f"permission denied reading '{path}'") from exc
    except OSError as exc:
        raise OSError(f"cannot read '{path}': {exc.strerror or exc}") from exc

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        try:
            values = [float(token) for token in tokens]
        except ValueError:
            raise ValueError(f"line {lineno}: non-numeric value in matrix data")
        if not all(np.isfinite(values)):
            raise ValueError(f"line {lineno}: matrix values must be finite")
        rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")

    width = len(rows[0])
    for index, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"matrix row {index} has {len(row)} values, expected {width}")

    return np.array(rows, dtype=float)
