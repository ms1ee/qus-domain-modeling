"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """
    Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns (Q, R) where Q is m x m orthogonal and R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r

            # Apply G = [[c, s], [-s, c]] to rows i-1 and i of R.
            row_a = R[i - 1, :].copy()
            row_b = R[i, :].copy()
            R[i - 1, :] = c * row_a + s * row_b
            R[i, :] = -s * row_a + c * row_b
            R[i, j] = 0.0

            # Accumulate Q = Q @ G^T so that A = Q @ R still holds.
            col_a = Q[:, i - 1].copy()
            col_b = Q[:, i].copy()
            Q[:, i - 1] = c * col_a + s * col_b
            Q[:, i] = -s * col_a + c * col_b

    R = np.triu(R)
    return Q, R
