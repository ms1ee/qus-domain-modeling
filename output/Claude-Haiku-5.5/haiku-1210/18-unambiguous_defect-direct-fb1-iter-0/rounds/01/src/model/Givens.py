import math

import numpy as np


def givens_rotation(A):
    """Full QR decomposition via Givens rotations.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper triangular, such that A = Q @ R.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Apply rotation G = [[c, s], [-s, c]] to rows j and i of R.
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0
            # Q = Q @ G^T: update columns j and i of Q.
            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    R = np.triu(R)
    return Q, R
