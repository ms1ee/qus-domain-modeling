"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_vector(x):
    """Return (v, beta) such that (I - beta * v v^T) x = alpha * e1.

    If no reflection is needed, beta is 0.0.
    """
    x = np.asarray(x, dtype=float)
    v = x.copy()
    normx = float(np.linalg.norm(x))
    if normx == 0.0:
        return v, 0.0
    if float(np.dot(x[1:], x[1:])) == 0.0 and x[0] >= 0.0:
        return v, 0.0
    alpha = -np.copysign(normx, x[0])
    v[0] = x[0] - alpha
    beta = 2.0 / float(v @ v)
    return v, beta


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        v, beta = householder_vector(R[k:, k])
        if beta == 0.0:
            continue
        R[k:, k:] -= beta * np.outer(v, v @ R[k:, k:])
        R[k + 1:, k] = 0.0
        Q[:, k:] -= beta * np.outer(Q[:, k:] @ v, v)
    return Q, R
