"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R via Givens rotations.

    Returns (Q, R) where Q is m x m orthogonal and R is m x n upper-triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            # Apply rotation G to rows i-1 and i of R
            row_prev = R[i - 1, :].copy()
            row_cur = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_cur
            R[i, :] = -s * row_prev + c * row_cur
            R[i, j] = 0.0
            # Accumulate Q <- Q G^T on columns i-1 and i
            col_prev = Q[:, i - 1].copy()
            col_cur = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_cur
            Q[:, i] = -s * col_prev + c * col_cur

    return Q, np.triu(R)
