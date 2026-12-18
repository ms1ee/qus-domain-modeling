"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the thin QR decomposition of A (m x n, m >= n) via modified Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R upper triangular of shape (n, n), and A = Q @ R.
    Raises ValueError if A is not 2-D, has fewer rows than columns, or
    has linearly dependent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(f"Gram-Schmidt requires rows >= columns, got shape {A.shape}")

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_vj = float(np.linalg.norm(V[:, j]))
        if norm_vj <= tol:
            raise ValueError("Matrix columns are linearly dependent; "
                             "Gram-Schmidt QR cannot be computed")
        R[j, j] = norm_vj
        Q[:, j] = V[:, j] / norm_vj
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
