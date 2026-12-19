import math

import numpy as np


def givens_rotation(A):
    """Orthogonal reduction by Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is orthogonal (m x m) and
    R is upper trapezoidal (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            row_a = R[i - 1, :].copy()
            row_b = R[i, :].copy()
            R[i - 1, :] = c * row_a + s * row_b
            R[i, :] = -s * row_a + c * row_b
            R[i, j] = 0.0

            col_a = Q[:, i - 1].copy()
            col_b = Q[:, i].copy()
            Q[:, i - 1] = c * col_a + s * col_b
            Q[:, i] = -s * col_a + c * col_b

    R = np.triu(R)
    return Q, R
