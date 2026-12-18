"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """
    Compute the reduced QR decomposition A = Q @ R using modified Gram-Schmidt.

    A must have full column rank and at least as many rows as columns.
    Returns (Q, R) where Q is m x n with orthonormal columns and R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires a matrix with rows >= columns.")

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError("Columns of the matrix are linearly dependent; "
                             "Gram-Schmidt QR cannot proceed.")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
