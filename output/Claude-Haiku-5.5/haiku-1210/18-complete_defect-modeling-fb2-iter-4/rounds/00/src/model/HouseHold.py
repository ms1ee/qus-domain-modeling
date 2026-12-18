"""Orthogonal reduction based on Householder reflections."""
import numpy as np


def householder_reflection(A):
    """Return full (Q, R) with A = Q @ R, Q orthogonal and R upper triangular."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a two-dimensional matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        alpha = -np.copysign(normx, x[0])
        v = x.copy()
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            continue
        v /= vnorm
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
