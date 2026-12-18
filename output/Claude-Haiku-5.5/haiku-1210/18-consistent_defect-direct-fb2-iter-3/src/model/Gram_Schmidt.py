"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def _as_float_matrix(A):
    arr = np.array(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    return arr


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R for a matrix with full column rank.

    Returns:
        Q: (m, n) matrix with orthonormal columns
        R: (n, n) upper-triangular matrix
    Raises:
        ValueError: if the matrix has more columns than rows or its columns
                    are linearly dependent.
    """
    A = _as_float_matrix(A)
    m, n = A.shape
    if m < n:
        raise ValueError(
            f"Gram-Schmidt QR requires rows >= columns, got shape ({m}, {n})")

    tol = np.finfo(float).eps * max(m, n) * max(np.linalg.norm(A), 1.0)

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        if norm_v <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j} reduces to zero)")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
