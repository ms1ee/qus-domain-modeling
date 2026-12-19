"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    Parameters
    ----------
    A : array_like, shape (m, n) with m >= n and linearly independent columns

    Returns
    -------
    (Q, R) : Q has shape (m, n) with orthonormal columns, R is (n, n) upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    tol = np.finfo(float).eps * max(m, n) * max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v = v - R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v <= tol:
            raise ValueError(
                f"Columns are linearly dependent at column {j + 1}; Gram-Schmidt QR cannot proceed."
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
