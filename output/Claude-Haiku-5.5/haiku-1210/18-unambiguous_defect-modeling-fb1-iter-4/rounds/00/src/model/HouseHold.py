"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-15


def householder_reflection(A):
    """Compute a full QR factorization A = Q @ R using Householder reflections.

    Q is m x m orthogonal and R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x < _EPS:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < _EPS:
            continue
        v /= vnorm
        # R[k:, k:] <- (I - 2 v v^T) R[k:, k:]
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        # Q[:, k:] <- Q[:, k:] (I - 2 v v^T)
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)
</content>
