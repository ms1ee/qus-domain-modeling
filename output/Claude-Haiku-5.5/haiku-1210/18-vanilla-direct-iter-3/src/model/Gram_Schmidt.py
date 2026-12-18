"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the thin QR decomposition of A using modified Gram-Schmidt.

    A must have shape m x n with m >= n and full column rank.
    Returns (Q, R) with Q of shape m x n (orthonormal columns) and R of
    shape n x n (upper triangular), such that A = Q @ R.
    Raises ValueError if A has more columns than rows or is rank deficient.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError(
            f"Gram-Schmidt QR requires rows >= columns, got {m}x{n}."
        )

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    V = A.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm <= tol:
            raise ValueError(
                "Gram-Schmidt QR failed: matrix is rank deficient "
                f"(column {j} is linearly dependent)."
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
