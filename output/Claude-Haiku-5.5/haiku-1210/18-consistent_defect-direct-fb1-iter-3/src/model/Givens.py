import math

import numpy as np


def givens_rotation(A):
    """Full QR decomposition via Givens rotations.

    Returns (Q, R) with Q of shape m x m (orthogonal), R of shape m x n
    (upper triangular), and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]], dtype=float)
            R[[j, i], :] = G @ R[[j, i], :]
            R[i, j] = 0.0
            # Q <- Q G^T acting on columns j and i
            Qj = Q[:, j].copy()
            Qi = Q[:, i].copy()
            Q[:, j] = c * Qj + s * Qi
            Q[:, i] = -s * Qj + c * Qi

    return Q, np.triu(R)
