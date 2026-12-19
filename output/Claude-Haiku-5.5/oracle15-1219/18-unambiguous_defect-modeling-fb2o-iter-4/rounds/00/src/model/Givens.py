import math

import numpy as np


def givens_rotation(A):
    """QR decomposition via Givens rotations.

    Returns (Q, R) with Q an m x m orthogonal matrix, R an m x n upper
    triangular matrix, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Qt = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            ra = R[i - 1, :].copy()
            rb = R[i, :].copy()
            R[i - 1, :] = c * ra + s * rb
            R[i, :] = -s * ra + c * rb
            R[i, j] = 0.0

            qa = Qt[i - 1, :].copy()
            qb = Qt[i, :].copy()
            Qt[i - 1, :] = c * qa + s * qb
            Qt[i, :] = -s * qa + c * qb

    R = np.triu(R)
    Q = Qt.T.copy()
    return Q, R
