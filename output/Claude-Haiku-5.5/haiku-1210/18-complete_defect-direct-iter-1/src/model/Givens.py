"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A using Givens rotations.

    Returns (Q, R) with Q of shape m x m orthogonal, R of shape m x n
    upper triangular, and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix.")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("givens_rotation requires a non-empty matrix.")

    R = A.copy()
    Q = np.eye(m)

    for j in range(min(m, n)):
        # Zero out entries below the diagonal in column j, bottom-up.
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            rows = [i - 1, i]
            R[rows, :] = G @ R[rows, :]
            R[i, j] = 0.0
            # Q = Q @ G^T for the affected columns.
            Q[:, rows] = Q[:, rows] @ G.T

    R = np.triu(R)
    return Q, R
