"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R, Q orthogonal (m x m) and
    R upper triangular (m x n), computed with Givens rotations.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r

            ra = R[i - 1, :].copy()
            rb = R[i, :].copy()
            R[i - 1, :] = c * ra + s * rb
            R[i, :] = -s * ra + c * rb
            R[i, j] = 0.0

            qa = Q[:, i - 1].copy()
            qb = Q[:, i].copy()
            Q[:, i - 1] = c * qa + s * qb
            Q[:, i] = -s * qa + c * qb

    return Q, np.triu(R)
