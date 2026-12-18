"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns Q (m x m, orthogonal) and R (m x n, upper trapezoidal).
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
            a = R[j, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            rj = R[j, :].copy()
            ri = R[i, :].copy()
            R[j, :] = c * rj + s * ri
            R[i, :] = -s * rj + c * ri
            R[i, j] = 0.0
            qj = Q[:, j].copy()
            qi = Q[:, i].copy()
            Q[:, j] = c * qj + s * qi
            Q[:, i] = -s * qj + c * qi

    return Q, np.triu(R)
