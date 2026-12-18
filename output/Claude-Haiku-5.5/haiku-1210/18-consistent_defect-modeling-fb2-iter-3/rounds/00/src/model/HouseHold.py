"""Orthogonal reduction based on Householder reflections."""
import numpy as np


def householder_reflection(A):
    """Full QR decomposition A = Q @ R using Householder reflections.

    Q has shape (m, m) and is orthogonal; R has shape (m, n) and is upper triangular.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        normx = np.linalg.norm(x)
        if normx == 0.0:
            continue
        alpha = -normx if x[0] >= 0 else normx
        v = x
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm == 0.0:
            continue
        v = v / vnorm
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, R
