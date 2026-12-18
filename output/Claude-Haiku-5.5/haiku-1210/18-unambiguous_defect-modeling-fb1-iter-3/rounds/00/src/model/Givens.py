"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition A = Q @ R using Givens rotations.

    Returns (Q, R) with Q orthogonal of shape (m, m) and R upper trapezoidal
    of shape (m, n).
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Givens reduction requires a two-dimensional matrix")
    m, n = A.shape

    R = A.copy()
    Qt = np.eye(m)  # accumulated rotations: Qt @ A = R

    for j in range(n):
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
    return Q, R
