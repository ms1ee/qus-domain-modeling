"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def _as_2d_float(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("Input must be a two-dimensional matrix.")
    return arr


def gram_schmidt(A):
    """Compute the reduced QR factorization A = Q R using Gram-Schmidt.

    Requires rows >= columns and linearly independent columns.

    Returns:
        (Q, R): Q is m x n with orthonormal columns, R is n x n upper triangular.
    """
    A = _as_2d_float(A)
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    scale = max(float(np.linalg.norm(A)), 1.0)
    tol = max(m, n) * np.finfo(float).eps * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                f"Columns are linearly dependent (column {j + 1}); "
                "Gram-Schmidt QR cannot proceed."
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
