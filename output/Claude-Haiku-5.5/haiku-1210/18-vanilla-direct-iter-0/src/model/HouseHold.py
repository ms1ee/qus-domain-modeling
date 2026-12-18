"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR factorization A = Q @ R with Householder reflections.

    Returns
    -------
    (Q, R) : Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * float(np.linalg.norm(x))
        v = x.copy()
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm < 1e-300:
            continue
        v /= vnorm

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
