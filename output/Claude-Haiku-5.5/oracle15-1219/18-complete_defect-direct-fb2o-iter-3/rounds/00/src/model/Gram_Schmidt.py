"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m x n, m >= n) with Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q of shape m x n with orthonormal columns,
    and R of shape n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError(f"Gram-Schmidt QR requires rows >= columns, got {m}x{n}.")

    eps = 1e-12
    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v = v - R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v < eps:
            raise ValueError(
                "Gram-Schmidt failed: matrix columns are linearly dependent."
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
