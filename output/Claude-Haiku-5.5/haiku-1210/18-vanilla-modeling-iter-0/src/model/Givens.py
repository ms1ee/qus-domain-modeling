"""QR decomposition based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Return full (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper trapezoidal (m x n)."""
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("QR factorization requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            a = R[j, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0

            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    return Q, R
