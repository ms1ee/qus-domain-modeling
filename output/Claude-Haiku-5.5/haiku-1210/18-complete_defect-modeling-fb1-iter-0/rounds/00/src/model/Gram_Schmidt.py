"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R via modified Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns and
    R of shape (n, n) upper triangular. Requires m >= n and linearly
    independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    original_norms = np.linalg.norm(A, axis=0)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        ref = max(1.0, original_norms[j])
        if norm_v <= 1e-12 * ref:
            raise ValueError(
                f"columns are linearly dependent (column {j + 1}); "
                "Gram-Schmidt QR cannot proceed"
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v
    return Q, R
