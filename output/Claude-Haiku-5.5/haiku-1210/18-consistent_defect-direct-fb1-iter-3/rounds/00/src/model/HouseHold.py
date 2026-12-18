import numpy as np


def householder_reflection(A):
    """Full QR decomposition via Householder reflections.

    Returns (Q, R) with Q of shape m x m (orthogonal), R of shape m x n
    (upper triangular), and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vn = float(np.linalg.norm(v))
        if vn == 0.0:
            continue
        v /= vn

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)
