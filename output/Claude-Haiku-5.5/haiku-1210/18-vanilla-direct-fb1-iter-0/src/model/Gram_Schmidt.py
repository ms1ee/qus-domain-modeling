"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    A must have full column rank and at least as many rows as columns.
    Returns Q (m x n, orthonormal columns) and R (n x n, upper triangular).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires rows >= columns "
            f"(got {m} x {n})"
        )

    tol = 1e-12 * max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j} vanishes)"
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
