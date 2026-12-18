"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the QR decomposition using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R. Q has shape m x n with orthonormal columns
    (columns corresponding to linearly dependent input columns are zero),
    and R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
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
