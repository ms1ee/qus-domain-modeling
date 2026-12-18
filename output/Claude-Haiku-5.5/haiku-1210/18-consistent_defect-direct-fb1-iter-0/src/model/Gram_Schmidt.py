"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q R via modified Gram-Schmidt.

    Args:
        A: numpy float array of shape (m, n) with m >= n and linearly
           independent columns.

    Returns:
        (Q, R): Q of shape (m, n) with orthonormal columns, R of shape (n, n)
        upper triangular, such that A = Q @ R.

    Raises:
        ValueError: if A has fewer rows than columns or its columns are
                    linearly dependent.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = 1e-12

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm = np.linalg.norm(v)
        if norm < tol:
            raise ValueError(f"columns are linearly dependent (column {j})")
        R[j, j] = norm
        Q[:, j] = v / norm

    return Q, R
