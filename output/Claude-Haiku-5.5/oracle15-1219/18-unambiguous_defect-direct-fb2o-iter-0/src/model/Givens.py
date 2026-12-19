"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A using Givens rotations.

    Returns (Q, R) with Q of shape m x m (orthogonal), R of shape m x n
    (upper trapezoidal), such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[[j, i], :] = G @ R[[j, i], :]
            R[i, j] = 0.0
            # Q <- Q G^T on columns j and i
            Gt = np.array([[c, -s], [s, c]])
            Q[:, [j, i]] = Q[:, [j, i]] @ Gt

    return Q, np.triu(R)
