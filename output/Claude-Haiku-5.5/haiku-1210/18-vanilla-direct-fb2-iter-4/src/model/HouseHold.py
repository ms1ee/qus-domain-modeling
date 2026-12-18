"""Orthogonal reduction via Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns Q (m x m, orthogonal) and R (m x n, upper triangular).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = A.shape
    R = A.copy()
    Q = np.eye(m)

    for k in range(min(m, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vv = v @ v
        if vv == 0.0:
            continue
        R[k:, :] -= np.outer(2.0 * v / vv, v @ R[k:, :])
        Q[:, k:] -= np.outer(Q[:, k:] @ v, 2.0 * v / vv)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
