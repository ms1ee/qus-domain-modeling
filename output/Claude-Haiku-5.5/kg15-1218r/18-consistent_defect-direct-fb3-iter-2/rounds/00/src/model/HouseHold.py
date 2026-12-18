"""QR decomposition based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Full QR decomposition A = Q R using Householder reflections.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    Q : ndarray, shape (m, m), orthogonal
    R : ndarray, shape (m, n), upper triangular
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        x = R[j:, j]
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * float(np.linalg.norm(x))
        v = x.copy()
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv == 0.0:
            continue
        v /= nv

        # R <- H R, with H = I - 2 v v^T acting on rows j..m-1
        R[j:, :] -= 2.0 * np.outer(v, v @ R[j:, :])
        R[j + 1:, j] = 0.0
        # Q <- Q H
        Q[:, j:] -= 2.0 * np.outer(Q[:, j:] @ v, v)

    return Q, R
