import numpy as np

EPS = 1e-12


def householder_reflection(A):
    """
    QR decomposition via Householder reflections.

    Returns (Q, R) with Q m x m orthogonal, R m x n upper triangular,
    such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x < EPS:
            continue
        alpha = -np.copysign(norm_x, x[0])
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v < EPS:
            continue
        v /= norm_v
        # Apply H = I - 2 v v^T to R from the left
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q @ H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)
