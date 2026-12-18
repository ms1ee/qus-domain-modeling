"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute A = Q @ R using Householder reflections.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (Q, R) : Q orthogonal of shape (m, m), R upper triangular of shape (m, n)
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection requires a two-dimensional matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        nx = np.linalg.norm(x)
        if nx == 0.0:
            continue
        alpha = -nx if x[0] >= 0 else nx
        v = x
        v[0] -= alpha
        vn = np.linalg.norm(v)
        if vn == 0.0:
            continue
        v /= vn

        # R <- H R, with H = I - 2 v v^T (symmetric, orthogonal)
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
