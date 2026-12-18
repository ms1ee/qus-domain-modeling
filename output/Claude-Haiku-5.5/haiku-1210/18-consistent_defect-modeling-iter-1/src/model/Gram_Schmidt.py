"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x n with orthonormal columns (zero columns for linearly dependent
    input columns), R is n x n upper-triangular.
    Requires m >= n.
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = V.shape
    if m < n:
        raise ValueError(
            f"Gram-Schmidt QR requires rows >= columns, got {m}x{n}"
        )

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = max(m, n) * np.finfo(float).eps * max(np.linalg.norm(V), 1.0)

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        if norm_v > tol:
            R[j, j] = norm_v
            Q[:, j] = V[:, j] / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
