import numpy as np


def householder_reflection(A, eps=1e-12):
    """
    Orthogonal reduction based on Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x <= eps:
            continue
        alpha = -np.sign(x[0]) * norm_x if x[0] != 0 else -norm_x
        v = x
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v <= eps:
            continue
        v /= norm_v

        # Apply H = I - 2 v v^T to the remaining rows of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = H_1 H_2 ... H_k.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
