"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m x n, m >= n).

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R of shape (n, n) upper triangular, and A = Q @ R.
    Raises ValueError if the columns of A are linearly dependent.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires a matrix with at least as many rows as columns"
        )

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    tol = 1e-12 * max(1.0, float(np.max(np.abs(A)))) if A.size else 1e-12

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j + 1} vanishes)"
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
