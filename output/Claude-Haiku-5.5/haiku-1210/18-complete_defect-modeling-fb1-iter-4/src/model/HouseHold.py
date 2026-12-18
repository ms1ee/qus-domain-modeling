"""Orthogonal reduction based on Householder reflections."""
import numpy as np


def householder_reflection(A):
    """Full QR factorization A = Q @ R using Householder reflections.

    Q is m x m orthogonal; R is m x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = A.shape
    R = A
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        nx = float(np.linalg.norm(x))
        if nx == 0.0:
            continue
        alpha = -nx if x[0] >= 0 else nx
        v = x.copy()
        v[0] -= alpha
        vn = float(np.linalg.norm(v))
        if vn == 0.0:
            continue
        v /= vn
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0
        R[k, k] = alpha

    return Q, np.triu(R)
