import math

import numpy as np


def givens_rotation(A):
    """
    QR decomposition via Givens rotations.

    Returns (Q, R) with A = Q @ R, Q of shape (m, m) orthogonal and
    R of shape (m, n) upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens rotation requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[j, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            idx = [j, i]
            R[idx, :] = G @ R[idx, :]
            R[i, j] = 0.0
            Q[:, idx] = Q[:, idx] @ G.T

    return Q, R
