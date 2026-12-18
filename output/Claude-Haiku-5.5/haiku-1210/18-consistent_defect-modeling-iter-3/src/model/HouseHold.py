"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R.

    Q is an m x m orthogonal matrix and R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        normx = np.linalg.norm(x)
        if normx == 0.0:
            continue
        alpha = -normx if x[0] >= 0 else normx
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm == 0.0:
            continue
        v /= vnorm
        # Apply H = I - 2 v v^T to the trailing block of R.
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        # Accumulate Q = H_1 H_2 ... H_k.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, np.triu(R)
