"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Full QR decomposition via Givens rotations.

    Returns (Q, R) with Q orthogonal (m x m), R upper trapezoidal (m x n),
    and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r

            # Rotate rows i-1 and i of R: G = [[c, s], [-s, c]].
            row_prev = R[i - 1, :].copy()
            row_cur = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_cur
            R[i, :] = -s * row_prev + c * row_cur
            R[i, j] = 0.0

            # Accumulate Q = Q @ G^T on columns i-1 and i.
            col_prev = Q[:, i - 1].copy()
            col_cur = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_cur
            Q[:, i] = -s * col_prev + c * col_cur

    return Q, np.triu(R)
