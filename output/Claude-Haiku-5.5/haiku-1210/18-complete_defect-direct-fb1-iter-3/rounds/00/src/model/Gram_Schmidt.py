"""QR decomposition via the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R using Gram-Schmidt.

    A must be an m x n matrix with m >= n and linearly independent columns.

    Returns:
        (Q, R): Q is m x n with orthonormal columns, R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    V = A.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                "columns of the matrix are linearly dependent; "
                "Gram-Schmidt QR cannot be computed"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
