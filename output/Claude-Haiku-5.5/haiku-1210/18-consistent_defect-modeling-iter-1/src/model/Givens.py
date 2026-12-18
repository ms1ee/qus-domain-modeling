"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x m orthogonal, R is m x n upper-triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    tol = np.finfo(float).eps * max(m, n) * max(np.linalg.norm(R), 1.0)

    for j in range(min(n, m - 1)):
        # Zero out entries below the diagonal, bottom to top.
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if abs(b) <= tol:
                R[i, j] = 0.0
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            # Row rotation G = [[c, s], [-s, c]] acting on rows (i-1, i).
            row_prev = R[i - 1, :].copy()
            row_curr = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_curr
            R[i, :] = -s * row_prev + c * row_curr
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T on columns (i-1, i).
            col_prev = Q[:, i - 1].copy()
            col_curr = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_curr
            Q[:, i] = -s * col_prev + c * col_curr

    return Q, np.triu(R)
