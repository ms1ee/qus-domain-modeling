"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m >= n).

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R upper triangular of shape (n, n), and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = float(np.linalg.norm(v))
        if norm_v <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j + 1})"
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
