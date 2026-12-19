"""Load matrix data from TXT files."""

import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def load_array(path, model):
    """
    Read a matrix from a TXT file.

    Values may be separated by commas, semicolons, or whitespace.
    Lines starting with '#' (after optional whitespace) are comments,
    blank lines are ignored, and '#' may also start an inline comment.

    Raises:
        ValueError: if the model is unsupported or the content is invalid.
        OSError: if the file cannot be opened or read.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}' (supported: {', '.join(SUPPORTED_MODELS)})"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            content = line.split("#", 1)[0].strip()
            if not content:
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
            values = []
            for token in tokens:
                try:
                    values.append(float(token))
                except ValueError:
                    raise ValueError(
                        f"line {lineno}: non-numeric value '{token}'"
                    ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values but found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    return np.array(rows, dtype=float)
