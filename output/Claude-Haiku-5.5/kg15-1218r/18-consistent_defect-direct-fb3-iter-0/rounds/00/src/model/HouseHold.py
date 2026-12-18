import numpy as np


def householder_qr(A):
    """
    Full QR factorization via Householder reflections.
    Returns (Q, R) with Q m x m orthogonal, R m x n upper triangular, A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        x0 = x[0]
        sign = 1.0 if x0 >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < 1e-300:
            continue
        v /= vnorm
        # R <- H R, H = I - 2 v v^T acting on rows k:
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)


def householder_reflection(A):
    """Returns (Q, R) with A = Q @ R, using Householder reflections."""
    return householder_qr(A)
