"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A (m x n) via Givens rotations.

    Returns (Q, R) with Q orthogonal of shape (m, m), R upper trapezoidal of
    shape (m, n), and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Qt = np.eye(m)  # accumulates G_k ... G_1 so that Qt @ A = R

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            Qt[[i - 1, i], :] = G @ Qt[[i - 1, i], :]
            R[i, j] = 0.0

    Q = Qt.T
    R = np.triu(R)
    return Q, R
