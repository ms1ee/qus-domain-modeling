"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Factor A (m x n) as A = Q @ R using Householder reflections.

    Returns:
        (Q, R): Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a two-dimensional matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m, n)):
        x = R[k:, k]
        nx = np.linalg.norm(x)
        if nx == 0.0:
            continue
        alpha = -np.copysign(nx, x[0])
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue

        # R <- H R on rows k..m-1, where H = I - 2 v v^T / (v^T v)
        R[k:, k:] -= np.outer(2.0 * v / vv, v @ R[k:, k:])
        R[k + 1:, k] = 0.0

        # Q <- Q H
        Q[:, k:] -= np.outer(Q[:, k:] @ v, 2.0 * v / vv)

    return Q, R
