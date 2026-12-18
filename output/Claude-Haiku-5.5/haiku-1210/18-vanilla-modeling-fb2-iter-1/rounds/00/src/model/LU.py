"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    For an m x n matrix A, returns (L, U, P) such that P @ A = L @ U where
      - P is an m x m permutation matrix,
      - L is m x k unit lower triangular (k = min(m, n)),
      - U is k x n upper triangular,
      - k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("A must be a two-dimensional matrix")
    m, n = A.shape
    k = min(m, n)

    U_work = A.copy()
    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(U_work[j:, j])))
        if p != j:
            U_work[[j, p], :] = U_work[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = U_work[j, j]
        if pivot == 0.0:
            # Column is zero below the diagonal; nothing to eliminate.
            continue
        for i in range(j + 1, m):
            factor = U_work[i, j] / pivot
            L[i, j] = factor
            U_work[i, j:] -= factor * U_work[j, j:]
            U_work[i, j] = 0.0

    U = U_work[:k, :].copy()
    P = np.eye(m)[perm]
    return L, U, P
