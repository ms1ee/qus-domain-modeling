"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_TOL = 1e-14


def householder_reflection(A):
    """Compute the full QR factorization A = Q R via Householder reflections.

    Returns:
        (Q, R): Q is m x m orthogonal, R is m x n upper trapezoidal,
        and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape

    R = A
    Q = np.eye(m)
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = _TOL * scale

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x <= tol:
            R[k + 1:, k] = 0.0
            continue

        sign = 1.0 if x[0] >= 0 else -1.0
        v = x.copy()
        v[0] += sign * norm_x
        vn = float(np.linalg.norm(v))
        if vn <= tol:
            R[k + 1:, k] = 0.0
            continue
        v /= vn

        # R <- H R on rows k:, with H = I - 2 v v^T
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H on columns k:
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
