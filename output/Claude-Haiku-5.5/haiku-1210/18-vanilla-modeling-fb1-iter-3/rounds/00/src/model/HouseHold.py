"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R, Q orthogonal (m x m) and
    R upper triangular (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        alpha = -np.copysign(normx, x[0])
        v = x
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv == 0.0:
            continue
        v /= nv
        # Apply H = I - 2 v v^T from the left to R, and accumulate into Q.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
