"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A via modified Gram-Schmidt.

    A must have full column rank with rows >= columns.
    Returns (Q, R) with A = Q @ R, Q having orthonormal columns and R upper
    triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if n > m:
        raise ValueError(
            "Gram-Schmidt requires rows >= columns (got %dx%d)" % (m, n))

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    eps = 1e-12

    for j in range(n):
        R[j, j] = np.linalg.norm(V[:, j])
        if R[j, j] < eps:
            raise ValueError(
                "Gram-Schmidt failed: columns are linearly dependent "
                "(rank deficient matrix)")
        Q[:, j] = V[:, j] / R[j, j]
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
