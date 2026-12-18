import numpy as np


def householder_reflection(A):
    """
    Orthogonal reduction using Householder reflections.

    Returns (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper triangular (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    steps = min(m - 1, n)
    for k in range(steps):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm == 0.0:
            continue
        v /= vnorm

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
