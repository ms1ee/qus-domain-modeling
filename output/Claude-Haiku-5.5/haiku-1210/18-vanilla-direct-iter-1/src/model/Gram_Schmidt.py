"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R via Gram-Schmidt.

    A must have full column rank and at least as many rows as columns.
    Returns Q with orthonormal columns (m x n) and upper triangular R (n x n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")

    m, n = A.shape
    if n > m:
        raise ValueError(
            "Gram-Schmidt QR requires rows >= columns (full column rank)"
        )

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        R[j, j] = np.linalg.norm(v)
        tol = 1e-10 * max(1.0, np.linalg.norm(A[:, j]))
        if R[j, j] <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j + 1})"
            )
        Q[:, j] = v / R[j, j]

    return Q, R
