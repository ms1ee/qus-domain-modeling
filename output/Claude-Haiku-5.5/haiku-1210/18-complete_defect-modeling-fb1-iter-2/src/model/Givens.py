"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute A = Q @ R with Givens rotations.

    Q is m x m orthogonal and R is m x n upper trapezoidal.

    Returns:
        (Q, R)
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    if not np.all(np.isfinite(R)):
        raise ValueError("matrix contains non-finite values")

    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        # Zero out entries below the diagonal in column j, bottom to top.
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0

            # Accumulate Q <- Q @ G^T.
            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    return Q, R
