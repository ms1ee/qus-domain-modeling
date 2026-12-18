"""Orthogonal reduction based on Givens rotations."""
import numpy as np


def givens_rotation(A):
    """Full QR decomposition A = Q @ R via Givens rotations.

    Returns (Q, R) with Q orthogonal m x m and R upper triangular m x n.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("matrix must be 2-D")
    if R.size == 0:
        raise ValueError("matrix must be non-empty")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            row_prev = R[i - 1, :].copy()
            row_cur = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_cur
            R[i, :] = -s * row_prev + c * row_cur
            R[i, j] = 0.0

            col_prev = Q[:, i - 1].copy()
            col_cur = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_cur
            Q[:, i] = -s * col_prev + c * col_cur

    return Q, np.triu(R)
