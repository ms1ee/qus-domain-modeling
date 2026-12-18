"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute A = Q @ R with Q orthogonal (m x m) and R upper trapezoidal (m x n)."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)
    eps = 1e-14

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            r = np.hypot(a, b)
            if abs(b) < eps:
                continue
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[i - 1:i + 1, :] = G @ R[i - 1:i + 1, :]
            R[i, j] = 0.0
            Q[:, i - 1:i + 1] = Q[:, i - 1:i + 1] @ G.T
    return Q, R
