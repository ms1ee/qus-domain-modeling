"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(v):
    text = "%.*f" % (DECIMAL_PRECISION, float(v))
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return text


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    if M.size == 0:
        return
    strings = [[_format_value(v) for v in row] for row in M]
    col_widths = [
        max(len(strings[i][j]) for i in range(M.shape[0]))
        for j in range(M.shape[1])
    ]
    for row in strings:
        print("  ".join(s.rjust(w) for s, w in zip(row, col_widths)))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    if M.ndim == 1:
        M = M.reshape(1, -1)
    return int(np.linalg.matrix_rank(M))
