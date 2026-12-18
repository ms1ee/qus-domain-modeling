import numpy as np

DEFAULT_PRECISION = 4


def format_array(A, precision=DEFAULT_PRECISION):
    """Returns the values of A as a formatted string with the given decimal precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    width = precision + 6
    lines = []
    for row in arr:
        cells = []
        for v in row:
            value = float(v)
            if abs(value) < 0.5 * 10 ** (-precision):
                value = 0.0
            cells.append(f"{value:{width}.{precision}f}")
        lines.append(" ".join(cells))
    return "\n".join(lines)


def print_array(A):
    """Prints only the values of A to stdout."""
    print(format_array(A))


def rank_of_matrix(A):
    """Returns the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
