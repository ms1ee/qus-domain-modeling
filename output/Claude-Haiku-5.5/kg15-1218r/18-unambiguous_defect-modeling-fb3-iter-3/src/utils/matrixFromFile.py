"""Load matrix data from TXT files."""

import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_SPLIT_PATTERN = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Read a matrix from a text file.

    The file may contain '#' comment lines (and inline comments after '#'),
    blank lines, and values separated by commas, semicolons, or whitespace.

    Args:
        path: path to the TXT data file.
        model: algorithm name, one of "LU", "QR", "HR", "GR", "URV".

    Returns:
        numpy.ndarray of float values.

    Raises:
        ValueError: unsupported model, malformed or empty data.
        FileNotFoundError: file does not exist.
        OSError: file cannot be read.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Expected one of: {', '.join(SUPPORTED_MODELS)}."
        )

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"Input file not found: '{path}'.")
    except IsADirectoryError:
        raise IsADirectoryError(f"Input path is a directory, not a file: '{path}'.")
    except UnicodeDecodeError:
        raise ValueError(f"Input file '{path}' is not a valid UTF-8 text file.")
    except PermissionError:
        raise PermissionError(f"Permission denied when reading '{path}'.")
    except OSError as exc:
        raise OSError(f"Cannot read input file '{path}': {exc}")

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"Invalid numeric value on line {lineno} of '{path}': '{content}'."
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"Inconsistent row length on line {lineno} of '{path}': "
                f"expected {width} values, found {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    return np.array(rows, dtype=float)
