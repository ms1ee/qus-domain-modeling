"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m x n, m >= n).

    Returns (Q, R) with Q of shape m x n having orthonormal columns,
    R of shape n x n upper triangular, and A = Q @ R.
    Raises ValueError if the columns of A are linearly dependent.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix.")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("gram_schmidt requires a non-empty matrix.")
    if n > m:
        raise ValueError(
            "gram_schmidt requires a matrix with rows >= columns "
            f"(got {m} x {n})."
        )

    tol = max(m, n) * np.finfo(float).eps * max(1.0, np.linalg.norm(A))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        if norm_v <= tol:
            raise ValueError(
                f"Columns are linearly dependent (column {j} vanishes); "
                "Gram-Schmidt QR requires full column rank."
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
