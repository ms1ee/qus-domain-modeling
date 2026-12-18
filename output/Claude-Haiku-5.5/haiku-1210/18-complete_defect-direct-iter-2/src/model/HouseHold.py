"""Orthogonal reduction via Householder reflections."""

import numpy as np

_TOL = 1e-12


def householder_reflection(A):
    """Full QR decomposition A = Q @ R using Householder reflections.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    Q : ndarray, shape (m, m)   orthogonal
    R : ndarray, shape (m, n)   upper trapezoidal
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x > _TOL:
            sign = 1.0 if x[0] >= 0 else -1.0
            v = x.copy()
            v[0] += sign * norm_x
            norm_v = np.linalg.norm(v)
            if norm_v > _TOL:
                v /= norm_v
                # R := H R  with H = I - 2 v v^T
                R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
                # Q := Q H
                Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
