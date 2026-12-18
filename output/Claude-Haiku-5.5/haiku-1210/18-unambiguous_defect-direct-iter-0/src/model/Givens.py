"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the QR decomposition using Givens rotations.

    Returns (Q, R) where Q is an m x m orthogonal matrix, R is an m x n
    upper triangular matrix, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r

            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0

            # Accumulate Q = Q G^T for the rotation acting on indices (j, i).
            M = np.array([[c, -s], [s, c]])
            Q[:, [j, i]] = Q[:, [j, i]] @ M

    return Q, R
