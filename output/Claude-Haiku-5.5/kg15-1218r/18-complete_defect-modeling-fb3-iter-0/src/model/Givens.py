"""Orthogonal reduction based on Givens rotations.

Returns a full orthogonal Q (m x m) and an upper trapezoidal R (m x n)
such that A = Q @ R.
"""

import math

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R using Givens rotations."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(n, m)):
        # Zero out entries below the diagonal in column j, bottom-up.
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Apply rotation G to rows (i-1, i) of R.
            row_a = R[i - 1, :].copy()
            row_b = R[i, :].copy()
            R[i - 1, :] = c * row_a + s * row_b
            R[i, :] = -s * row_a + c * row_b
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T on columns (i-1, i).
            col_a = Q[:, i - 1].copy()
            col_b = Q[:, i].copy()
            Q[:, i - 1] = c * col_a + s * col_b
            Q[:, i] = -s * col_a + c * col_b

    R = np.triu(R)
    return Q, R
