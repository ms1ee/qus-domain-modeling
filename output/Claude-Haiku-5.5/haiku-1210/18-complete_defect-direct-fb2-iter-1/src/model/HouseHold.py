"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with Q of shape m x m (orthogonal), R of shape m x n
    (upper triangular), such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue
        w = 2.0 * v / vv
        # R <- H R on rows k..m-1
        R[k:, :] -= np.outer(w, v @ R[k:, :])
        # Q <- Q H on columns k..m-1
        Q[:, k:] -= np.outer(Q[:, k:] @ v, w)

    R = np.triu(R)
    return Q, R
